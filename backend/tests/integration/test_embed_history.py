"""Saved conversations and memory for signed-in embedded chat users, across sign-ins."""

import json

import httpx
from app.chat import engine, providers
from app.persistence.models import EmbedConversation
from app.persistence.session import open_session
from app.services import embed_history
from sqlalchemy import select
from tests import helpers
from tests.helpers import api
from tests.integration import test_embed as base
from tests.integration.test_switches_and_chat import events, model  # noqa: F401 - fixture

IDS = {"tok_andi_0123456789": 11, "tok_budi_0123456789": 22}


def shop(request: httpx.Request) -> httpx.Response:
    """The test shop, whose identity endpoint also says which user the token belongs to."""

    response = base.shop(request)
    token = request.headers.get("authorization", "").removeprefix("Bearer ")
    if request.url.path == "/api/me" and response.status_code == 200:
        return httpx.Response(200, json={**json.loads(response.content), "id": IDS[token]})
    return response


def session_for(client, widget, email):
    password = base.USERS[email][0]
    return base.sign_in(client, widget, email, password).json()["data"]["session"]


def history(client, widget, session, path=""):
    return client.get(f"/api/embed/v1/w/{widget['public_id']}/conversations{path}",
                      headers={"Authorization": f"Bearer {session}"})


def turn(client, widget, session, message, conversation_id=None):
    body = {"message": message, **({"conversation_id": conversation_id} if conversation_id else {})}
    return events(client.post(f"/api/embed/v1/w/{widget['public_id']}/turn", json=body,
                              headers={"Authorization": f"Bearer {session}"}))


def test_a_user_continues_their_conversation_after_signing_in_again(admin, monkeypatch, model):  # noqa: F811
    script, record = model
    helpers.dns(monkeypatch)
    client = admin["client"]
    with helpers.source(shop):
        _cid, widget = base.connect(admin)
        first = session_for(client, widget, "andi@shop.test")
        assert client.get(f"/api/embed/v1/w/{widget['public_id']}/config",
                          headers={"Authorization": f"Bearer {first}"}).json()["data"]["history"] is True

        script[:] = [providers.Step(text="Kamu punya 2 pesanan.")]
        done = turn(client, widget, first, "Pesanan saya ada berapa?")[-1]
        assert done[0] == "done" and done[1]["conversation_id"]
        conversation_id = done[1]["conversation_id"]

        # Signed out and back in: a new session, the same person, the same conversations.
        client.post(f"/api/embed/v1/w/{widget['public_id']}/sign-out", headers={"Authorization": f"Bearer {first}"})
        second = session_for(client, widget, "andi@shop.test")
        listed = history(client, widget, second).json()["data"]["conversations"]
        assert [(item["id"], item["title"], item["messages"]) for item in listed] == \
            [(conversation_id, "Pesanan saya ada berapa?", 2)]
        opened = history(client, widget, second, f"/{conversation_id}").json()["data"]
        assert [item["text"] for item in opened["messages"]] == ["Pesanan saya ada berapa?", "Kamu punya 2 pesanan."]

        # Continuing: the saved messages are what the model sees, whatever history the page sends.
        script[:] = [providers.Step(text="Yang terbesar INV-A1.")]
        again = turn(client, widget, second, "Yang paling besar?", conversation_id)[-1][1]
        assert again["conversation_id"] == conversation_id
        assert [item["content"] for item in record["messages"]] == [
            "Pesanan saya ada berapa?", "Kamu punya 2 pesanan.", "Yang paling besar?"]
        assert history(client, widget, second).json()["data"]["conversations"][0]["messages"] == 4

        # Another user sees none of it, and cannot open or continue it.
        budi = session_for(client, widget, "budi@shop.test")
        assert history(client, widget, budi).json()["data"]["conversations"] == []
        assert history(client, widget, budi, f"/{conversation_id}").status_code == 404
        refused = client.post(f"/api/embed/v1/w/{widget['public_id']}/turn",
                              json={"message": "hi", "conversation_id": conversation_id},
                              headers={"Authorization": f"Bearer {budi}"})
        assert refused.status_code == 404

        # Stored encrypted; the user can delete it.
        db = open_session()
        try:
            row = db.scalar(select(EmbedConversation))
            assert "INV-A1" not in row.messages_ciphertext and "Pesanan" not in row.title_ciphertext
        finally:
            db.close()
        assert client.delete(f"/api/embed/v1/w/{widget['public_id']}/conversations/{conversation_id}",
                             headers={"Authorization": f"Bearer {second}"}).status_code == 200
        assert history(client, widget, second).json()["data"]["conversations"] == []


def test_a_report_card_comes_back_with_its_conversation(admin, monkeypatch, model):  # noqa: F811
    script, record = model
    helpers.dns(monkeypatch)
    client = admin["client"]
    link = "https://hub.test/api/files/v1/" + "r" * 43
    made = {"name": "laporan-pesanan.pdf", "url": link, "size": 48213, "media_type": "application/pdf",
            "expires_at": "2026-01-09T10:00:00+00:00"}

    async def report(self, arguments, readable):
        return {"success": True, "data": {"file": made["name"]}}, dict(made)

    monkeypatch.setattr(engine.Turn, "_report", report)
    with helpers.source(shop):
        _cid, widget = base.connect(admin)
        session = session_for(client, widget, "andi@shop.test")
        script[:] = [providers.Step(calls=[providers.ToolCall("c1", "create_pdf_report", {"title": "Pesanan", "sections": [{"heading": "Semua"}]})],
                                    stop="tool_use"),
                     providers.Step(text="Laporannya sudah siap di bawah.")]
        got = turn(client, widget, session, "Buatkan laporan pesanan")
        assert [data["url"] for kind, data in got if kind == "file"] == [link]
        conversation_id = got[-1][1]["conversation_id"]

        # After a refresh the conversation is opened again: the answer keeps its report card.
        opened = history(client, widget, session, f"/{conversation_id}").json()["data"]["messages"]
        assert opened[1] == {"role": "assistant", "text": "Laporannya sudah siap di bawah.",
                             "files": [{"name": "laporan-pesanan.pdf", "url": link, "size": 48213,
                                        "expires_at": "2026-01-09T10:00:00+00:00"}]}

        # When the conversation continues, the model is told the file was given and that its link has run out.
        script[:] = [providers.Step(text="Sama-sama.")]
        turn(client, widget, session, "Makasih", conversation_id)
        assert [item["content"] for item in record["messages"]] == [
            "Buatkan laporan pesanan",
            "Laporannya sudah siap di bawah.\n\n[Files given to the user: laporan-pesanan.pdf (deleted: its 24-hour "
            "link expired)]",
            "Makasih"]


def test_only_hub_report_links_are_kept_with_an_answer():
    kept = embed_history._files([
        {"name": "a.pdf", "url": "/api/files/v1/" + "a" * 43, "size": 10},
        {"name": "evil", "url": "javascript:alert(1)"},
        {"name": "elsewhere", "url": "https://evil.test/download/" + "b" * 43},
        {"name": "b.pdf", "url": "https://hub.test/api/files/v1/" + "b" * 43, "size": True},
        "not a file"])
    assert [(item["name"], item["size"]) for item in kept] == [("a.pdf", 10), ("b.pdf", 0)]


def test_without_a_user_id_conversations_last_one_session(admin, monkeypatch, model):  # noqa: F811
    script, _record = model
    helpers.dns(monkeypatch)
    client = admin["client"]
    with helpers.source(base.shop):  # /api/me gives only the name
        _cid, widget = base.connect(admin)
        first = session_for(client, widget, "andi@shop.test")
        script[:] = [providers.Step(text="Halo!")]
        turn(client, widget, first, "Halo")
        assert len(history(client, widget, first).json()["data"]["conversations"]) == 1
        second = session_for(client, widget, "andi@shop.test")
        assert history(client, widget, second).json()["data"]["conversations"] == []


def test_admin_previews_neither_save_nor_read_conversations(admin, monkeypatch, model):  # noqa: F811
    script, _record = model
    helpers.dns(monkeypatch)
    client = admin["client"]
    with helpers.source(shop):
        cid, widget = base.connect(admin)
        session = session_for(client, widget, "andi@shop.test")
        script[:] = [providers.Step(text="Halo Andi.")]
        turn(client, widget, session, "Halo")
        link = api(admin, "GET", f"/connectors/{cid}/embed/users", expect=200).json()["data"][0]
        token = api(admin, "POST", f"/connectors/{cid}/embed/preview", {"link_id": link["id"]}, expect=200).json()["data"]["token"]
        config = client.get(f"/api/embed/v1/w/{widget['public_id']}/config",
                            headers={"Authorization": f"Bearer {token}"}).json()["data"]
        assert config["history"] is False
        assert history(client, widget, token).status_code == 401
        script[:] = [providers.Step(text="Pratinjau.")]
        assert "conversation_id" not in turn(client, widget, token, "Coba")[-1][1]
        assert len(history(client, widget, session).json()["data"]["conversations"]) == 1


def test_memory_follows_an_identified_user_into_the_embedded_chat(admin, monkeypatch, model):  # noqa: F811
    script, record = model
    helpers.dns(monkeypatch)
    client = admin["client"]
    with helpers.source(shop):
        cid, widget = base.connect(admin)
        api(admin, "PATCH", f"/connectors/{cid}/memory", {"enabled": True}, expect=200)
        first = session_for(client, widget, "andi@shop.test")
        script[:] = [providers.Step(calls=[providers.ToolCall("c1", "save_memory", {"text": "Suka laporan mingguan"})],
                                  stop="tool_use"),
                   providers.Step(text="Siap, aku ingat.")]
        turn(client, widget, first, "Ingat ya, aku suka laporan mingguan")
        assert "save_memory" in record["tools"]
        assert json.loads(record["results"][0][0].content)["success"] is True

        second = session_for(client, widget, "andi@shop.test")
        script[:] = [providers.Step(calls=[providers.ToolCall("c1", "recall_memory", {})], stop="tool_use"),
                   providers.Step(text="Laporan mingguan.")]
        turn(client, widget, second, "Apa yang kamu ingat?")
        recalled = json.loads(record["results"][-1][0].content)["data"]
        assert [note["text"] for note in recalled["notes"]] == ["Suka laporan mingguan"]

        budi = session_for(client, widget, "budi@shop.test")
        script[:] = [providers.Step(calls=[providers.ToolCall("c1", "recall_memory", {})], stop="tool_use"),
                   providers.Step(text="Belum ada.")]
        turn(client, widget, budi, "Apa yang kamu ingat?")
        assert json.loads(record["results"][-1][0].content)["data"]["notes"] == []


def test_memory_stays_off_when_the_app_does_not_say_who_the_user_is(admin, monkeypatch, model):  # noqa: F811
    script, record = model
    helpers.dns(monkeypatch)
    client = admin["client"]
    with helpers.source(base.shop):
        cid, widget = base.connect(admin)
        api(admin, "PATCH", f"/connectors/{cid}/memory", {"enabled": True}, expect=200)
        session = session_for(client, widget, "andi@shop.test")
        script[:] = [providers.Step(text="Halo!")]
        turn(client, widget, session, "Halo")
        assert "save_memory" not in record["tools"] and "recall_memory" not in record["tools"]
