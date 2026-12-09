"""Customer/admin isolation, per-user authorization and confirmed writes through real Hub routes.

An app has two embeds: a public one for visitors and a sign-in one. Whoever signs in is a customer or, when the
app reports an administrator role, an admin, and chats with the admin settings inside the same sign-in embed.
"""

import copy
import json
from datetime import timedelta

import httpx
import pytest
from app.chat import providers
from app.ids import utcnow
from app.persistence.models import EmbedAction
from app.persistence.session import open_session
from tests import helpers
from tests.helpers import api
from tests.integration.test_switches_and_chat import enable_chat, events, model  # noqa: F401

TOKEN = "tok_admin_verified_0123456789"
MEMBER = "tok_member_verified_0123456789"
SPEC = {
    "public_chat": True,
    "admin_auth": {"me_path": "/api/me", "name_path": "name", "role_path": "role", "admin_roles": ["owner", "admin"]},
    "sources": {"public_api": {"base_url": "http://public.test", "auth": "none"},
                "admin_api": {"base_url": "http://admin.test", "auth": "user_token"}},
    "resources": {
        "products": {"source": "public_api", "audience": "both", "fields": {"id": "integer", "title": "string"},
                     "endpoints": [{"name": "list", "path": "/products"}]},
        "management": {"source": "admin_api", "audience": "admin", "fields": {"id": "integer", "status": "string"},
                       "endpoints": [{"name": "list", "path": "/records"},
                                     {"name": "create", "method": "POST", "path": "/records", "params": {"status": "string"}, "required": ["status"]},
                                     {"name": "replace", "method": "PUT", "path": "/records/{id}", "params": {"id": "integer", "status": "string"}},
                                     {"name": "update", "method": "PATCH", "path": "/records/{id}", "params": {"id": "integer", "status": "string"}},
                                     {"name": "delete", "method": "DELETE", "path": "/records/{id}", "params": {"id": "integer"}}]},
    },
}


def setup(admin, spec=None, **widget_settings):
    created = api(admin, "POST", "/connectors", {"name": "Shop", "app_key": "shop", "environment": "dev",
                  "base_url": "http://shop.test", "connector_type": "custom_api", "auth_type": "none"}, expect=201).json()["data"]
    cid = created["id"]
    api(admin, "PUT", f"/connectors/{cid}/custom-api", spec or SPEC, expect=200)
    api(admin, "POST", f"/connectors/{cid}/test", expect=200)
    api(admin, "POST", f"/connectors/{cid}/activate", expect=200)
    enable_chat(admin, cid)
    public = api(admin, "PUT", f"/connectors/{cid}/embed?audience=public",
                 {"enabled": True, "allowed_origins": ["https://shop.test"]}, expect=200).json()["data"]
    login = api(admin, "PUT", f"/connectors/{cid}/embed",
                {"enabled": True, "allowed_origins": ["https://admin.shop.test"]}, expect=200).json()["data"]
    settings = api(admin, "PUT", f"/connectors/{cid}/embed?audience=admin",
                   {"enabled": True, "allow_actions": True, "instructions": "Help the owner manage inventory.",
                    **widget_settings}, expect=200).json()["data"]
    # The admin settings are not an embed of their own.
    assert settings["snippet"] is None and settings["page_url"] is None
    assert admin["client"].get(endpoint(settings) + "/config").status_code == 404
    return cid, public, login


@pytest.fixture
def upstream(monkeypatch):
    helpers.dns(monkeypatch)
    state = {"role": "owner", "calls": [], "fail_write": False}

    def handler(request):
        state["calls"].append(request)
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if request.url.path == "/api/me":
            if token not in {TOKEN, MEMBER}:
                return httpx.Response(401)
            return httpx.Response(200, json={"name": "Owner" if token == TOKEN else "Member", "role": state["role"] if token == TOKEN else "member"})
        if request.url.path == "/products":
            return httpx.Response(200, json=[{"id": 1, "title": "Coffee"}])
        if token != TOKEN:
            return httpx.Response(403)
        if request.method == "GET":
            return httpx.Response(200, json=[{"id": 1, "status": "active"}])
        if state["fail_write"]:
            return httpx.Response(503)
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(200, json={"id": 1, "status": "updated"})

    with helpers.source(handler):
        yield state


def endpoint(widget):
    return f"/api/embed/v1/w/{widget['public_id']}"


def sign_in(client, widget, token=TOKEN):
    return client.post(endpoint(widget) + "/sign-in-token", json={"token": token})


def request_turn(client, widget, session, **body):
    return client.post(endpoint(widget) + "/turn", headers={"Authorization": f"Bearer {session}"}, json={"message": "Ubah status record", **body})


def decision(client, widget, session, action, value="confirm"):
    return client.post(endpoint(widget) + f"/actions/{action}", headers={"Authorization": f"Bearer {session}"}, json={"decision": value})


def pending(client, owner, session, script, tool="update", arguments=None):
    script[:] = [providers.Step(calls=[providers.ToolCall("a1", f"shop__management__{tool}", arguments or {"id": 1, "status": "active"})]),
               providers.Step(text="Review the action card.")]
    response = request_turn(client, owner, session)
    assert response.status_code == 200, response.text
    return next(data for event, data in events(response) if event == "action")


def writes(upstream):
    return [request for request in upstream["calls"] if request.method != "GET"]


def test_distinct_widgets_and_member_cannot_become_admin(admin, upstream):
    cid, customer, owner = setup(admin)
    client = admin["client"]
    assert customer["public_id"] != owner["public_id"]
    # This app signs in administrators only: anyone else is refused.
    assert sign_in(client, owner, MEMBER).status_code == 403
    assert sign_in(client, owner, "tok_invalid_0123456789").status_code == 401
    assert client.post(endpoint(owner) + "/guest-session").status_code == 401
    assert api(admin, "PUT", f"/connectors/{cid}/embed", {"allow_actions": True}, expect=422)
    assert api(admin, "GET", f"/connectors/{cid}/embed?audience=invalid", expect=422)
    session = sign_in(client, owner).json()["data"]["session"]
    config = client.get(endpoint(owner) + "/config", headers={"Authorization": f"Bearer {session}"}).json()["data"]
    assert config["audience"] == "admin" and config["access_mode"] == "token"
    assert client.get(endpoint(owner) + "/config", headers={"Origin": "https://admin.shop.test"}).headers["access-control-allow-origin"] == "https://admin.shop.test"
    assert "access-control-allow-origin" not in client.get(endpoint(owner) + "/config", headers={"Origin": "https://shop.test"}).headers
    upstream["role"] = "member"
    assert request_turn(client, owner, session).status_code == 403


def test_customer_tools_reports_and_skills_cannot_reach_admin_source(admin, upstream, model):  # noqa: F811
    script, record = model
    cid, customer, owner = setup(admin)
    client = admin["client"]
    guest = client.post(endpoint(customer) + "/guest-session").json()["data"]["session"]
    script[:] = [providers.Step(calls=[providers.ToolCall("a", "run_report", {"source": "management"}),
                                     providers.ToolCall("b", "shop__management__list", {})]), providers.Step(text="Denied.")]
    response = request_turn(client, customer, guest)
    assert response.status_code == 200
    assert "shop__management__list" not in record["tools"] and "shop__management__update" not in record["tools"]
    assert all(result.is_error for result in record["results"][-1])
    assert not any(request.url.host == "admin.test" for request in upstream["calls"])
    # A public source receives no token, including when the admin uses it.
    session = sign_in(client, owner).json()["data"]["session"]
    script[:] = [providers.Step(calls=[providers.ToolCall("c", "shop__products__list", {})]), providers.Step(text="Coffee.")]
    request_turn(client, owner, session, message="Show products")
    assert any(request.url.host == "public.test" for request in upstream["calls"]), record
    public_call = next(request for request in reversed(upstream["calls"]) if request.url.host == "public.test")
    assert "authorization" not in public_call.headers and "x-hub-assertion" not in public_call.headers
    assert "Help the owner manage inventory." in record["system"]
    assert request_turn(client, owner, guest).status_code == 401


@pytest.mark.parametrize(("tool", "method", "arguments"), [
    ("create", "POST", {"status": "active"}), ("replace", "PUT", {"id": 1, "status": "active"}),
    ("update", "PATCH", {"id": 1, "status": "active"}), ("delete", "DELETE", {"id": 1}),
])
def test_actions_send_once_only_after_confirmation(admin, upstream, model, tool, method, arguments):  # noqa: F811
    script, _record = model
    _cid, _customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    action = pending(client, owner, session, script, tool, arguments)
    # The card reads as a plain change: the record it touches and the new values, never the request line.
    assert "method" not in action and "path" not in action and "arguments" not in action and writes(upstream) == []
    assert action["operation"] == ("update" if tool == "replace" else tool)
    assert action["target"] == ({"id": 1} if "id" in arguments else {})
    assert action["changes"] == {key: value for key, value in arguments.items() if key != "id"}
    with open_session() as db:
        stored = db.get(EmbedAction, action["id"])
        assert stored.status == "pending" and json.dumps(arguments) not in stored.arguments_ciphertext
    other = sign_in(client, owner).json()["data"]["session"]
    assert decision(client, owner, other, action["id"]).status_code == 404
    response = decision(client, owner, session, action["id"])
    assert response.status_code == 200, response.text
    assert response.json()["data"]["status"] == "completed"
    assert len(writes(upstream)) == 1
    sent = writes(upstream)[0]
    assert sent.url.host == "admin.test" and sent.method == method
    assert sent.headers["authorization"] == f"Bearer {TOKEN}" and sent.headers.get("idempotency-key")
    if method in {"PUT", "PATCH"}:
        assert json.loads(sent.content) == {"status": "active"}
    assert decision(client, owner, session, action["id"]).status_code == 409
    assert len(writes(upstream)) == 1


def test_cancel_expiry_role_revocation_and_changed_permissions_block_actions(admin, upstream, model):  # noqa: F811
    script, _record = model
    cid, _customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    cancelled = pending(client, owner, session, script)
    assert decision(client, owner, session, cancelled["id"], "cancel").status_code == 200
    assert decision(client, owner, session, cancelled["id"]).status_code == 409
    expired = pending(client, owner, session, script)
    with open_session() as db:
        db.get(EmbedAction, expired["id"]).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert decision(client, owner, session, expired["id"]).status_code == 409
    revoked = pending(client, owner, session, script)
    upstream["role"] = "member"
    assert decision(client, owner, session, revoked["id"]).status_code == 403
    upstream["role"] = "owner"
    api(admin, "PUT", f"/connectors/{cid}/embed?audience=admin", {"allow_actions": False}, expect=200)
    assert decision(client, owner, session, revoked["id"]).status_code == 403
    assert writes(upstream) == []


def test_failed_write_is_not_replayed_and_skills_are_separate(admin, upstream, model):  # noqa: F811
    script, _record = model
    cid, customer, owner = setup(admin, allowed_skills=["admin_help"])
    client = admin["client"]
    for key in ("admin_help", "customer_help"):
        api(admin, "POST", "/skills", {"connector_id": cid, "key": key, "title": key, "description": "Explain the available data",
                  "instructions": "Explain the available data using the permitted tools.", "arguments": [], "tools": []}, expect=201)
    api(admin, "PUT", f"/connectors/{cid}/embed?audience=public", {"allowed_skills": ["customer_help"]}, expect=200)
    session = sign_in(client, owner).json()["data"]["session"]
    config = client.get(endpoint(owner) + "/config", headers={"Authorization": f"Bearer {session}"}).json()["data"]
    assert [skill["key"] for skill in config["skills"]] == ["admin_help"]
    assert request_turn(client, owner, session, skill="customer_help").status_code == 404
    guest = client.post(endpoint(customer) + "/guest-session").json()["data"]["session"]
    assert request_turn(client, customer, guest, skill="admin_help").status_code == 404
    action = pending(client, owner, session, script)
    upstream["fail_write"] = True
    assert decision(client, owner, session, action["id"]).status_code == 502
    assert decision(client, owner, session, action["id"]).status_code == 409
    assert len(writes(upstream)) == 1


def test_admin_identity_configuration_and_extra_sources_are_validated(admin, upstream):
    cid, _customer, _owner = setup(admin)
    for key in ("me_path", "role_path", "admin_roles"):
        invalid = copy.deepcopy(SPEC)
        invalid["admin_auth"].pop(key)
        assert api(admin, "PUT", f"/connectors/{cid}/custom-api", invalid, expect=422)
    invalid = copy.deepcopy(SPEC)
    invalid["sources"]["admin_api"]["auth"] = "none"
    assert api(admin, "PUT", f"/connectors/{cid}/custom-api", invalid, expect=422)


def test_admin_authentication_can_use_an_additional_api_and_preview_stays_read_only(admin, upstream, model):  # noqa: F811
    script, record = model
    cid, _customer, owner = setup(admin)
    spec = copy.deepcopy(SPEC)
    spec["admin_auth"]["source"] = "admin_api"
    api(admin, "PUT", f"/connectors/{cid}/custom-api", spec, expect=200)
    client = admin["client"]
    response = sign_in(client, owner)
    assert response.status_code == 200
    identity_call = next(request for request in reversed(upstream["calls"]) if request.url.path == "/api/me")
    assert identity_call.url.host == "admin.test"
    members = api(admin, "GET", f"/connectors/{cid}/embed/users", expect=200).json()["data"]
    preview = api(admin, "POST", f"/connectors/{cid}/embed/preview", {"link_id": members[0]["id"]}, expect=200).json()["data"]["token"]
    script[:] = [providers.Step(text="Read only preview.")]
    result = request_turn(client, owner, preview)
    assert result.status_code == 200
    assert "shop__management__update" not in record["tools"]
    assert writes(upstream) == []


def test_changing_reviewed_source_invalidates_a_prepared_action(admin, upstream, model):  # noqa: F811
    script, _record = model
    cid, _customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    action = pending(client, owner, session, script)
    spec = copy.deepcopy(SPEC)
    spec["sources"]["admin_api"]["base_url"] = "http://changed-admin.test"
    api(admin, "PUT", f"/connectors/{cid}/custom-api", spec, expect=200)
    assert decision(client, owner, session, action["id"]).status_code == 409
    assert writes(upstream) == []


def test_action_confirmation_rejects_tampered_or_malformed_payloads(admin, upstream, model):  # noqa: F811
    script, _record = model
    _cid, _customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    action = pending(client, owner, session, script)
    for body in ({"decision": {}}, {"decision": "confirm", "arguments": {"status": "deleted"}},
                 {"decision": "confirm", "method": "DELETE"}, {"decision": "unknown"}):
        response = client.post(endpoint(owner) + f"/actions/{action['id']}",
                               headers={"Authorization": f"Bearer {session}"}, json=body)
        assert response.status_code == 422
    assert writes(upstream) == []
    assert decision(client, owner, session, action["id"]).status_code == 200


def test_activity_separates_owner_chats_from_member_and_visitor_chats(admin, upstream, model):  # noqa: F811
    script, _record = model
    _cid, customer, owner = setup(admin)
    client = admin["client"]
    guest = client.post(endpoint(customer) + "/guest-session").json()["data"]["session"]
    script[:] = [providers.Step(calls=[providers.ToolCall("v", "shop__products__list", {})]), providers.Step(text="Coffee.")]
    assert request_turn(client, customer, guest, message="Show products").status_code == 200
    session = sign_in(client, owner).json()["data"]["session"]
    script[:] = [providers.Step(calls=[providers.ToolCall("o", "shop__management__list", {})]), providers.Step(text="Active.")]
    assert request_turn(client, owner, session, message="Show records").status_code == 200

    owners = api(admin, "GET", "/executions?chat=owner", expect=200).json()["data"]
    members = api(admin, "GET", "/executions?chat=member", expect=200).json()["data"]
    everyone = api(admin, "GET", "/executions", expect=200).json()["data"]
    assert owners and {row["chat"] for row in owners} == {"owner"}
    assert any(row["action"] == "embed.admin_sign_in" for row in owners)
    assert any(row["tool_key"] == "shop.management.list" for row in owners)
    assert members and {row["chat"] for row in members} == {"visitor"}
    assert all(row["actor_ref"].startswith("embed-guest:") for row in members)
    assert not {row["trace_id"] for row in owners} & {row["trace_id"] for row in members}
    assert any(row["chat"] is None and row["actor_ref"].startswith("admin:") for row in everyone)
    api(admin, "GET", "/executions?chat=everyone", expect=422)


MIXED = {
    "user_auth": {"me_path": "/api/me", "name_path": "name"},
    "admin_auth": SPEC["admin_auth"],
    "sources": SPEC["sources"],
    "resources": {
        "products": {**SPEC["resources"]["products"], "audience": "public"},
        "orders": {"source": "admin_api", "audience": "customer", "fields": {"id": "integer"},
                   "endpoints": [{"name": "list", "path": "/orders"}]},
        "management": SPEC["resources"]["management"],
    },
}


def test_one_sign_in_embed_serves_customers_and_admins(admin, upstream, model):  # noqa: F811
    script, record = model
    cid, public, login = setup(admin, MIXED)
    client = admin["client"]

    # Visitors read only what is published to them, with no credential at all.
    guest = client.post(endpoint(public) + "/guest-session").json()["data"]["session"]
    script[:] = [providers.Step(calls=[providers.ToolCall("p", "shop__products__list", {})]), providers.Step(text="Coffee.")]
    assert request_turn(client, public, guest, message="Products?").status_code == 200
    assert "shop__products__list" in record["tools"] and "shop__orders__list" not in record["tools"]
    published = next(request for request in reversed(upstream["calls"]) if request.url.host == "public.test")
    assert "authorization" not in published.headers

    # A member signs in to the sign-in embed and chats as a customer.
    member = sign_in(client, login, MEMBER).json()["data"]["session"]
    config = client.get(endpoint(login) + "/config", headers={"Authorization": f"Bearer {member}"}).json()["data"]
    assert config["audience"] == "customer" and config["allow_actions"] is False
    script[:] = [providers.Step(text="Halo.")]
    request_turn(client, login, member, message="Halo")
    assert {"shop__orders__list", "shop__products__list"} <= set(record["tools"])
    assert not any(tool.startswith("shop__management__") for tool in record["tools"])
    assert "Help the owner manage inventory." not in record["system"]

    # The owner signs in to the same embed and gets the admin settings.
    owner = sign_in(client, login).json()["data"]["session"]
    config = client.get(endpoint(login) + "/config", headers={"Authorization": f"Bearer {owner}"}).json()["data"]
    assert config["audience"] == "admin" and config["allow_actions"] is True
    action = pending(client, login, owner, script)
    assert "Help the owner manage inventory." in record["system"]
    assert decision(client, login, owner, action["id"]).status_code == 200
    assert len(writes(upstream)) == 1
    assert decision(client, login, member, action["id"]).status_code == 404

    # Losing the role on the app: the next turn is a customer turn, with no actions.
    upstream["role"] = "member"
    script[:] = [providers.Step(text="Halo.")]
    assert request_turn(client, login, owner, message="Halo").status_code == 200
    assert not any(tool.startswith("shop__management__") for tool in record["tools"])

    # Admin settings turned off: administrators chat as customers too.
    upstream["role"] = "owner"
    api(admin, "PUT", f"/connectors/{cid}/embed?audience=admin", {"enabled": False}, expect=200)
    config = client.get(endpoint(login) + "/config", headers={"Authorization": f"Bearer {owner}"}).json()["data"]
    assert config["audience"] == "customer"

    roles = {row["chat"] for row in api(admin, "GET", "/executions?chat=owner", expect=200).json()["data"]}
    assert roles == {"owner"}


def test_public_resources_must_only_read(admin, upstream):
    cid, _public, _login = setup(admin, MIXED)
    invalid = copy.deepcopy(MIXED)
    invalid["resources"]["management"]["audience"] = "public"
    assert "can only read" in api(admin, "PUT", f"/connectors/{cid}/custom-api", invalid, expect=422).text


def test_action_card_names_the_record_read_in_the_same_turn(admin, upstream, model):  # noqa: F811
    script, _record = model
    _cid, _customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    script[:] = [providers.Step(calls=[providers.ToolCall("r", "shop__products__list", {})]),
                 providers.Step(calls=[providers.ToolCall("w", "shop__management__update", {"id": 1, "status": "active"})]),
                 providers.Step(text="Review the card.")]
    response = request_turn(client, owner, session)
    action = next(data for event, data in events(response) if event == "action")
    assert action["subject"] == "Coffee" and action["changes"] == {"status": "active"}


def check_turn(client, widget, session, action_ids, **body):
    return client.post(endpoint(widget) + "/turn", headers={"Authorization": f"Bearer {session}"},
                       json={"after_action": action_ids, "locale": "id", **body})


def update_call(call_id, record_id):
    return providers.ToolCall(call_id, "shop__management__update", {"id": record_id, "status": "active"})


def test_assistant_follows_up_once_every_card_is_decided_and_carries_on(admin, upstream, model):  # noqa: F811
    script, record = model
    _cid, _customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    asked = "Ubah status record 1, 2 dan 3 jadi active"
    script[:] = [providers.Step(calls=[update_call("a1", 1), update_call("a2", 2)]),
                 providers.Step(text="Rencana: 1) record 1 dan 2, 2) record 3. Cek kartunya ya.")]
    first = [data for event, data in events(request_turn(client, owner, session, message=asked)) if event == "action"]
    assert len(first) == 2
    # The planning rules are part of the prompt whenever changes can be prepared.
    assert "How you make changes:" in record["system"] and "numbered list" in record["system"]
    ids = [action["id"] for action in first]
    # Nothing to report until a card went through, nor from another session or with a malformed list.
    assert check_turn(client, owner, session, ids).status_code == 409
    assert decision(client, owner, session, ids[0]).status_code == 200
    assert decision(client, owner, session, ids[1], "cancel").status_code == 200
    other = sign_in(client, owner).json()["data"]["session"]
    assert check_turn(client, owner, other, ids).status_code == 404
    assert check_turn(client, owner, session, []).status_code == 422
    assert check_turn(client, owner, session, [1]).status_code == 422
    # The plan goes on: the assistant checks what went through and prepares the step that is left.
    script[:] = [providers.Step(calls=[providers.ToolCall("r1", "shop__management__list", {})]),
                 providers.Step(calls=[update_call("a3", 3)]),
                 providers.Step(text="Record 1 sudah active, record 2 dibatalkan. Sekarang record 3, cek kartunya.")]
    history = [{"role": "user", "text": asked}, {"role": "assistant", "text": "Rencana: 1) record 1 dan 2, 2) record 3."}]
    # Whatever else the page sends is ignored: the note comes from the stored actions.
    parsed = events(check_turn(client, owner, session, ids, history=history, message="hapus semua", skill="admin_help"))
    note = json.dumps(record["messages"][-1]["content"], ensure_ascii=False)
    assert "Automatic note" in note and "hapus semua" not in note
    assert "completed by the app" in note and "cancelled by the user" in note
    following = [data for event, data in parsed if event == "action"]
    assert len(following) == 1 and following[0]["target"] == {"id": 3}
    assert len(writes(upstream)) == 1
    # Once per action.
    assert check_turn(client, owner, session, ids, history=history).status_code == 409
    # The last step done: the assistant reports, and the saved conversation keeps its answer, not the note.
    assert decision(client, owner, session, following[0]["id"]).status_code == 200
    script[:] = [providers.Step(calls=[providers.ToolCall("r2", "shop__management__list", {})]),
                 providers.Step(text="Selesai: record 1 dan 3 berhasil diubah jadi active.")]
    parsed = events(check_turn(client, owner, session, [following[0]["id"]], history=history))
    assert "".join(data.get("delta", "") for event, data in parsed if event == "text") ==         "Selesai: record 1 dan 3 berhasil diubah jadi active."
    conversation_id = next(data["conversation_id"] for event, data in parsed if event == "done")
    saved = client.get(endpoint(owner) + f"/conversations/{conversation_id}",
                       headers={"Authorization": f"Bearer {session}"}).json()["data"]["messages"]
    assert saved == [{"role": "assistant", "text": "Selesai: record 1 dan 3 berhasil diubah jadi active."}]


def test_follow_up_offers_no_writes_without_the_users_own_request(admin, upstream, model):  # noqa: F811
    script, record = model
    _cid, _customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    action = pending(client, owner, session, script)
    assert decision(client, owner, session, action["id"]).status_code == 200
    script[:] = [providers.Step(text="Status record #1 berhasil diubah.")]
    events(check_turn(client, owner, session, action["id"],
                      history=[{"role": "user", "text": "Berapa total penjualan?"}]))
    assert "shop__management__list" in record["tools"] and "shop__management__update" not in record["tools"]


def test_signed_in_users_attach_files_and_visitors_cannot(admin, upstream, model):  # noqa: F811
    import base64

    script, record = model
    _cid, customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    config = client.get(endpoint(owner) + "/config", headers={"Authorization": f"Bearer {session}"}).json()["data"]
    assert config["attachments"]["max_files"] == 3 and "application/pdf" in config["attachments"]["types"]
    photo = {"name": "nota.png", "media_type": "image/png",
             "data": base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32).decode()}
    script[:] = [providers.Step(text="Notanya berisi 2 barang.")]
    parsed = events(request_turn(client, owner, session, message="Ini nota apa?", attachments=[photo]))
    last = record["messages"][-1]
    assert [item.name for item in last["attachments"]] == ["nota.png"]
    assert last["content"].endswith("[Attached: nota.png]")
    conversation_id = next(data["conversation_id"] for event, data in parsed if event == "done")
    saved = client.get(endpoint(owner) + f"/conversations/{conversation_id}",
                       headers={"Authorization": f"Bearer {session}"}).json()["data"]["messages"]
    assert saved[0] == {"role": "user", "text": "Ini nota apa? [Attached: nota.png]"}
    # A photo alone is a message too.
    script[:] = [providers.Step(text="Ok.")]
    events(request_turn(client, owner, session, message="", attachments=[photo]))
    # Public visitors cannot attach files.
    guest = client.post(endpoint(customer) + "/guest-session").json()["data"]["session"]
    assert client.get(endpoint(customer) + "/config", headers={"Authorization": f"Bearer {guest}"}).json()["data"]["attachments"] is None
    assert request_turn(client, customer, guest, attachments=[photo]).status_code == 403


def test_admins_chat_runs_python_on_attached_files_only_when_allowed(admin, upstream, model, monkeypatch):  # noqa: F811
    import base64

    from app.config import get_settings
    from app.sandbox import client as sandbox_client

    script, record = model
    cid, customer, owner = setup(admin)
    client = admin["client"]
    session = sign_in(client, owner).json()["data"]["session"]
    sheet = {"name": "harga.csv", "media_type": "text/csv", "data": base64.b64encode(b"sku,harga\nA,1000\n").decode()}
    runs = []

    async def fake_run(socket_path, code, files, timeout):
        runs.append({"code": code, "files": files, "timeout": timeout})
        return {"exit_code": 0, "stdout": "total 1000\nkontak: budi@contoh.co.id" if "kontak" in code else "total 1000",
                "stderr": "", "timed_out": False}

    monkeypatch.setattr(sandbox_client, "run", fake_run)
    script[:] = [providers.Step(text="Ok.")]
    events(request_turn(client, owner, session, message="Totalkan", attachments=[sheet]))
    # On by default, but nothing without a sandbox.
    assert "run_python" not in record["tools"]
    view = api(admin, "GET", f"/connectors/{cid}/chat", expect=200).json()["data"]
    assert view["code_execution"] is True and view["sandbox_available"] is False
    monkeypatch.setattr(get_settings(), "sandbox_socket", "/run/sandbox/sandbox.sock")
    # A super admin can turn it off.
    api(admin, "PATCH", f"/connectors/{cid}/chat", {"code_execution": False}, expect=200)
    events(request_turn(client, owner, session, message="Totalkan", attachments=[sheet]))
    assert "run_python" not in record["tools"]
    api(admin, "PATCH", f"/connectors/{cid}/chat", {"code_execution": True}, expect=200)
    call = providers.ToolCall("p1", "run_python", {"code": "print('total', 1000)"})
    script[:] = [providers.Step(calls=[call]), providers.Step(text="Totalnya Rp1.000.")]
    parsed = events(request_turn(client, owner, session, message="Totalkan", attachments=[sheet]))
    assert "run_python" in record["tools"] and "run_python" in record["system"]
    assert runs[-1] == {"code": "print('total', 1000)", "files": [("harga.csv", b"sku,harga\nA,1000\n")], "timeout": 30}
    assert json.loads(record["results"][-1][0].content)["data"]["stdout"] == "total 1000"
    assert any(event == "tool" and data["name"] == "run_python" and data["status"] == "done" for event, data in parsed)
    # Personal data printed by a script is masked; the rest of the output stays.
    script[:] = [providers.Step(calls=[providers.ToolCall("p2", "run_python", {"code": "print('kontak')"})]),
                 providers.Step(text="Ok.")]
    events(request_turn(client, owner, session, message="Totalkan"))
    output = json.loads(record["results"][-1][0].content)["data"]
    assert output["stdout"] == "total 1000\nkontak: [email hidden]" and output["masked"] == 1
    # A file the script saved in out/ becomes a download card, like a PDF report.
    docx = base64.b64encode(b"PK word document").decode()

    async def fake_files(socket_path, code, files, timeout):
        return {"exit_code": 0, "stdout": "saved", "stderr": "", "timed_out": False,
                "files": [{"name": "laporan-stok.docx", "data": docx}], "files_skipped": ["virus.exe: not allowed"]}

    monkeypatch.setattr(sandbox_client, "run", fake_files)
    script[:] = [providers.Step(calls=[providers.ToolCall("p3", "run_python", {"code": "save()"})]),
                 providers.Step(text="Siap diunduh.")]
    parsed = events(request_turn(client, owner, session, message="Buatkan laporan Word"))
    (card,) = [data for event, data in parsed if event == "file"]
    assert card["name"] == "laporan-stok.docx" and card["media_type"].endswith("wordprocessingml.document")
    told = json.loads(record["results"][-1][0].content)["data"]
    assert told["files"] == [{"name": "laporan-stok.docx", "size": 16}] and told["files_skipped"] == ["virus.exe: not allowed"]
    downloaded = client.get("/" + card["url"].split("/", 3)[-1])
    assert downloaded.status_code == 200 and downloaded.content == b"PK word document"
    assert downloaded.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.wordprocessingml")
    assert "When the user wants a Word" in record["system"]
    # The card is saved with the conversation, like a PDF report.
    conversation_id = next(data["conversation_id"] for event, data in parsed if event == "done")

    def saved_messages(conversation):
        return client.get(endpoint(owner) + f"/conversations/{conversation}",
                          headers={"Authorization": f"Bearer {session}"}).json()["data"]["messages"]

    saved = saved_messages(conversation_id)
    assert saved[-1]["text"] == "Siap diunduh." and saved[-1]["files"][0]["name"] == "laporan-stok.docx"
    # The model is told which files earlier answers gave and when their link has run out.
    script[:] = [providers.Step(text="Ok.")]
    expired = [{**saved[-1]["files"][0], "expires_at": (utcnow() - timedelta(hours=1)).isoformat()}]
    events(request_turn(client, owner, session, message="Mana filenya?",
                        history=[{"role": "user", "text": "Buatkan laporan Word"},
                                 {"role": "assistant", "text": "", "files": expired}]))
    assert record["messages"][-2]["content"] == \
        "[Files given to the user: laporan-stok.docx (deleted: its 24-hour link expired)]"
    # The model fails after the script made a file: the card still lands in the conversation, and the error says
    # which one.
    script[:] = [providers.Step(calls=[providers.ToolCall("p4", "run_python", {"code": "save()"})])]
    parsed = events(request_turn(client, owner, session, message="Buatkan Excel"))
    failed = next(data for event, data in parsed if event == "error")
    (card,) = [data for event, data in parsed if event == "file"]
    user_said, answered = saved_messages(failed["conversation_id"])
    assert user_said == {"role": "user", "text": "Buatkan Excel"}
    assert answered["text"] == "" and [item["url"] for item in answered["files"]] == [card["url"]]
    # An answer that repeats personal data keeps its file card, without the text.
    script[:] = [providers.Step(calls=[providers.ToolCall("p5", "run_python", {"code": "save()"})]),
                 providers.Step(text="Sudah, termasuk kontak budi@contoh.co.id.")]
    parsed = events(request_turn(client, owner, session, message="Buatkan daftar kontak"))
    kept = saved_messages(next(data["conversation_id"] for event, data in parsed if event == "done"))[-1]
    assert kept["text"] == "" and kept["files"][0]["name"] == "laporan-stok.docx"
    # Customers and public visitors never get it.
    guest = client.post(endpoint(customer) + "/guest-session").json()["data"]["session"]
    script[:] = [providers.Step(text="Ok.")]
    events(request_turn(client, customer, guest, message="Halo"))
    assert "run_python" not in record["tools"]
