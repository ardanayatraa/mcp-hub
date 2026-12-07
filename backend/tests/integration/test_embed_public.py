"""Public Embed must open without account login and never inherit private-user access."""

from datetime import timedelta

import pytest
from app.chat import providers
from app.config import get_settings
from app.persistence.models import Application, Connector, EmbedLink
from app.persistence.session import open_session
from app.services import embed
from sqlalchemy import select
from tests import helpers
from tests.helpers import api
from tests.integration.test_custom_api import SEEN, SPEC, dummyjson
from tests.integration.test_embed import chat, shop
from tests.integration.test_embed import connect as private_connect
from tests.integration.test_switches_and_chat import enable_chat, events, model  # noqa: F401


def connect(admin):
    created = api(admin, "POST", "/connectors", {
        "name": "Public catalog", "app_key": "catalog", "environment": "dev", "base_url": "http://dummyjson.test",
        "connector_type": "custom_api", "auth_type": "none"}, expect=201).json()["data"]
    assert created["custom_spec"] == {"public_chat": True}
    cid = created["id"]
    api(admin, "PUT", f"/connectors/{cid}/custom-api", {**SPEC, "public_chat": True}, expect=200)
    api(admin, "POST", f"/connectors/{cid}/test", expect=200)
    api(admin, "POST", f"/connectors/{cid}/activate", expect=200)
    enable_chat(admin, cid)
    widget = api(admin, "PUT", f"/connectors/{cid}/embed?audience=public", {"enabled": True}, expect=200).json()["data"]
    assert widget["audience"] == "public" and widget["snippet"]
    assert widget["ready"]["public_chat"] and widget["ready"]["access_configured"]
    assert not widget["ready"]["user_sign_in"]
    return cid, widget


def guest(client, widget):
    response = client.post(f"/api/embed/v1/w/{widget['public_id']}/guest-session")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()["data"]["session"]


def test_public_chat_reads_without_login_or_upstream_credentials(admin, monkeypatch, model):  # noqa: F811
    helpers.dns(monkeypatch)
    script, record = model
    client = admin["client"]
    SEEN.clear()
    with helpers.source(dummyjson):
        cid, widget = connect(admin)
        url = f"/api/embed/v1/w/{widget['public_id']}"
        config = client.get(url + "/config").json()["data"]
        assert config["access_mode"] == "public" and config["sign_in"] == [] and config["user"] is None
        token = guest(client, widget)
        assert token.startswith("eg_")
        signed = client.get(url + "/config", headers={"Authorization": f"Bearer {token}"}).json()["data"]
        assert signed["user"] == {"name": None, "preview": False, "guest": True}
        script += [providers.Step(calls=[providers.ToolCall("c1", "catalog__product__daftar_produk", {})], stop="tool_use"),
                   providers.Step(text="Nasi dan Teh tersedia.")]
        stream = events(chat(client, widget, token, "Produk apa saja?"))
        assert any(kind == "text" and "Nasi" in str(body) for kind, body in stream)
        assert "Nasi" in record["results"][-1][0].content
        assert all("authorization" not in request.headers for request in SEEN)
        assert not {"recall_memory", "save_memory", "forget_memory"} & set(record["tools"])
        assert client.post(url + "/sign-in", json={"fields": {}}).status_code == 422
        assert client.post(url + "/sign-in-token", json={"token": "tok_test_12345678"}).status_code == 422
        assert api(admin, "GET", f"/connectors/{cid}/embed/users", expect=200).json()["data"] == []
    with open_session() as db:
        assert db.scalar(select(EmbedLink)) is None
        connector = db.scalar(select(Connector).where(Connector.id == cid))
        application = db.get(Application, connector.app_id)
        widget_row = embed.widget_for(db, application, "public")
        caller = embed.guest_caller(application, connector, widget_row, {"visitor": "test"})
        assert not caller.can_write and not caller.allows("save_memory")


def test_guest_tokens_are_bound_expire_and_stop_when_access_changes(admin, monkeypatch, model):  # noqa: F811
    helpers.dns(monkeypatch)
    client = admin["client"]
    with helpers.source(dummyjson):
        cid, widget = connect(admin)
        token = guest(client, widget)
        for bad in ("", "eg_bad.signature", token + "x"):
            assert chat(client, widget, bad).status_code == 401
        with open_session() as db:
            connector = db.get(Connector, cid)
            row = embed.widget_for(db, db.get(Application, connector.app_id), "public")
            assert embed.guest_claims(row, "eg_bad.é", get_settings()) is None
            assert embed.guest_claims(row, token, get_settings())
            original = row.public_id
            row.public_id = "w_other_widget_123"
            assert embed.guest_claims(row, token, get_settings()) is None
            row.public_id = original
            now = embed.utcnow()
            with monkeypatch.context() as patch:
                patch.setattr(embed, "utcnow", lambda: now + timedelta(seconds=embed.GUEST_SECONDS + 1))
                assert embed.guest_claims(row, token, get_settings()) is None
        api(admin, "PUT", f"/connectors/{cid}/embed?audience=public", {"enabled": False}, expect=200)
        assert chat(client, widget, token).status_code == 404
        api(admin, "PUT", f"/connectors/{cid}/embed?audience=public", {"enabled": True}, expect=200)
        # Switching a published API back to per-user tokens closes the public embed and its sessions.
        api(admin, "PUT", f"/connectors/{cid}/custom-api", {**SPEC, "user_auth": {}}, expect=200)
        assert client.post(f"/api/embed/v1/w/{widget['public_id']}/guest-session").status_code == 404
        assert chat(client, widget, token).status_code == 404


def test_guest_quotas_survive_new_tokens_and_tool_limits_apply(admin, monkeypatch, model):  # noqa: F811
    helpers.dns(monkeypatch)
    script, record = model
    client = admin["client"]
    with helpers.source(dummyjson):
        cid, widget = connect(admin)
        api(admin, "PUT", f"/connectors/{cid}/embed?audience=public", {"allowed_tools": ["catalog__product__daftar_produk"]},
            expect=200)
        monkeypatch.setattr(get_settings(), "chat_rate_limit", 1)
        first, second = guest(client, widget), guest(client, widget)
        assert first != second
        script += [providers.Step(text="Halo!")]
        events(chat(client, widget, first, "Halo"))
        assert "catalog__product__daftar_produk" in record["tools"]
        assert "catalog__product__cari_produk" not in record["tools"]
        limited = chat(client, widget, second, "Halo lagi")
        assert limited.status_code == 429 and limited.json()["error"]["code"] == "RATE_LIMITED"


def test_private_widgets_cannot_issue_guest_sessions(admin, monkeypatch, model):  # noqa: F811
    helpers.dns(monkeypatch)
    with helpers.source(shop):
        _cid, widget = private_connect(admin)
        assert admin["client"].post(f"/api/embed/v1/w/{widget['public_id']}/guest-session").status_code == 401


@pytest.mark.parametrize("auth_type", ["none", "bearer", "header"])
def test_public_spec_cannot_mix_private_auth_or_connection_secrets(admin, monkeypatch, auth_type):
    helpers.dns(monkeypatch)
    created = api(admin, "POST", "/connectors", {
        "name": "Test", "app_key": "catalog", "environment": "dev", "base_url": "http://dummyjson.test",
        "connector_type": "custom_api", "auth_type": auth_type, "auth_header": "X-API-Key",
        "secret": "test-secret-12345"}, expect=201).json()["data"]
    path = f"/connectors/{created['id']}/custom-api"
    api(admin, "PUT", path, {**SPEC, "public_chat": True, "user_auth": {}}, expect=422)
    api(admin, "PUT", path, {**SPEC, "public_chat": "yes"}, expect=422)
    if auth_type != "none":
        api(admin, "PUT", path, {**SPEC, "public_chat": True}, expect=422)
