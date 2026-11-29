"""Custom Messages providers: real Hub requests with a deterministic upstream transport."""

import json

import httpx
import pytest
from app.chat import providers, registry
from app.chat.anthropic_compatible import AnthropicCompatibleConversation
from app.config import get_settings
from app.errors import HubError
from app.persistence.models import ChatSetting
from tests import helpers
from tests.helpers import api, connect_app, delegation, issue_key
from tests.integration.test_model_providers import (  # noqa: F401
    SECRET,
    Upstream,
    add_provider,
    upstream,
)


def message(text="Hello", *, content=None, stop="end_turn"):
    return {"content": content if content is not None else [{"type": "text", "text": text}], "stop_reason": stop,
            "usage": {"input_tokens": 12, "output_tokens": 5}}


def events(*items):
    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                          text="".join(f"data: {json.dumps(item)}\n\n" for item in items))


def test_custom_messages_provider_metadata_auth_and_probe(admin, upstream):  # noqa: F811
    row = add_provider(admin, protocol="anthropic", base_url="https://api.acme.test/v1/messages",
                       headers={"Anthropic-Version": "2023-06-01"})
    assert row["base_url"] == "https://api.acme.test/v1"
    assert row["protocol"] == "anthropic" and row["auth_header"] == "x-api-key"
    assert SECRET not in json.dumps(row)
    upstream.fake = Upstream(httpx.Response(404), httpx.Response(200, json=message()))
    tested = api(admin, "POST", f"/model-providers/{row['id']}/test", expect=200).json()["data"]
    assert tested["status"] == "error"  # a missing catalog needs an explicit model for a completion probe
    api(admin, "PATCH", f"/model-providers/{row['id']}", {"default_model": "my-model"}, expect=200)
    upstream.fake = Upstream(httpx.Response(404), httpx.Response(200, json=message()))
    tested = api(admin, "POST", f"/model-providers/{row['id']}/test", expect=200).json()["data"]
    assert tested["status"] == "ok"
    first, second = upstream.fake.requests
    assert [first.url.path, second.url.path] == ["/v1/models", "/v1/messages"]
    assert second.headers["x-api-key"] == SECRET and "authorization" not in second.headers
    assert second.headers.get_list("anthropic-version") == ["2023-06-01"]
    assert json.loads(second.content)["max_tokens"] == 1
    api(admin, "PATCH", f"/model-providers/{row['id']}", {"protocol": "not-a-protocol"}, expect=422)


@pytest.mark.parametrize("style", ["bearer", "none"])
def test_messages_providers_use_only_their_configured_credential(admin, monkeypatch, upstream, style):  # noqa: F811
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "native-key-must-not-be-forwarded")
    row = add_provider(admin, protocol="anthropic", auth_style=style, api_key=SECRET if style == "bearer" else "")
    upstream.fake = Upstream(httpx.Response(200, json={"data": [{"id": "my-model"}]}))
    api(admin, "POST", f"/model-providers/{row['id']}/test", expect=200)
    headers = upstream.fake.requests[0].headers
    assert "x-api-key" not in headers and "native-key-must-not-be-forwarded" not in str(headers)
    assert headers.get("authorization") == (f"Bearer {SECRET}" if style == "bearer" else None)


@pytest.mark.parametrize("streaming", [False, True])
def test_custom_messages_chat_runs_a_tool_and_returns_its_result(admin, monkeypatch, upstream, streaming):  # noqa: F811
    helpers.dns(monkeypatch)
    with helpers.source():
        app = connect_app(admin)
        add_provider(admin, protocol="anthropic", streaming=streaming)
        chat = api(admin, "PATCH", f"/connectors/{app['connector_id']}/chat",
                   {"enabled": True, "provider": "acme", "model": "my-model"}, expect=200).json()["data"]
        assert next(p for p in chat["options"]["providers"] if p["id"] == "acme")["kind"] == "anthropic_compatible"
        if streaming:
            upstream.fake = Upstream(
                events({"type": "message_start", "message": {"content": []}},
                       {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                       {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Checking. "}},
                       {"type": "content_block_start", "index": 1, "content_block": {
                           "type": "tool_use", "id": "tool_1", "name": "run_report", "input": {}}},
                       {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"source":'}},
                       {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '"projects"}'}},
                       {"type": "message_delta", "delta": {"stop_reason": "tool_use"}}, {"type": "message_stop"}),
                events({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                       {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "You have 4 projects."}},
                       {"type": "message_delta", "delta": {"stop_reason": "end_turn"}}, {"type": "message_stop"}),
            )
        else:
            upstream.fake = Upstream(httpx.Response(200, json=message(content=[
                {"type": "text", "text": "Checking. "},
                {"type": "tool_use", "id": "tool_1", "name": "run_report", "input": {"source": "projects"}}], stop="tool_use")),
                httpx.Response(200, json=message("You have 4 projects.")))
        token = issue_key(admin)
        response = admin["client"].post("/chat/v1/turn", headers={"Authorization": f"Bearer {token}",
                                        "X-Hub-Delegation": delegation()}, json={"message": "How many projects?"})
        assert response.status_code == 200 and '"status": "done"' in response.text
        text = "".join(json.loads(line[6:])["delta"] for line in response.text.splitlines()
                       if line.startswith("data: ") and '"delta"' in line)
        assert text == "Checking. You have 4 projects."
        first, second = upstream.fake.requests
        body, followup = json.loads(first.content), json.loads(second.content)
        assert first.url.path == "/v1/messages" and first.headers["x-api-key"] == SECRET
        assert body["stream"] is streaming and body["max_tokens"] == 16000
        assert "cache_control" not in body and "output_config" not in body and "betas" not in body
        assert "input_schema" in body["tools"][0] and "eager_input_streaming" not in body["tools"][0]
        result = followup["messages"][-1]["content"][0]
        assert result["type"] == "tool_result" and result["tool_use_id"] == "tool_1" and result["is_error"] is False
        assert "4" in result["content"]


def test_custom_messages_provider_also_works_through_model_gateway(admin, monkeypatch, upstream):  # noqa: F811
    helpers.dns(monkeypatch)
    with helpers.source():
        app = connect_app(admin)
        add_provider(admin, protocol="anthropic", default_model="my-model")
        api(admin, "PATCH", f"/connectors/{app['connector_id']}/chat",
            {"enabled": True, "provider": "acme", "model": "my-model"}, expect=200)
        upstream.fake = Upstream(httpx.Response(200, json=message(content=[
            {"type": "tool_use", "id": "call_a", "name": "lookup", "input": {"id": 9}}], stop="tool_use")))
        response = admin["client"].post("/gateway/v1/chat/completions", headers={"Authorization": f"Bearer {issue_key(admin)}"},
            json={"model": "acme/my-model", "messages": [{"role": "system", "content": "Be brief"}, {"role": "user", "content": "Find 9"}],
                  "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}],
                  "tool_choice": "required"})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["choices"][0]["finish_reason"] == "tool_calls"
        assert json.loads(data["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]) == {"id": 9}
        assert data["usage"] == {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17}
        sent = json.loads(upstream.fake.requests[0].content)
        assert sent["system"] == "Be brief" and sent["tool_choice"] == {"type": "any"}


@pytest.mark.parametrize("reply", [
    httpx.Response(401, json={"error": {"message": "Bad key"}}),
    httpx.Response(200, headers={"content-type": "text/event-stream"}, text="data: " + "x" * (providers.MAX_STREAM_BYTES + 1)),
    httpx.Response(200, text="x" * (providers.MAX_STREAM_BYTES + 1)),
    events({"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "id": "bad", "name": "run_report", "input": {}}},
           {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": "{"}},
           {"type": "message_delta", "delta": {"stop_reason": "tool_use"}}, {"type": "message_stop"}),
    events({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": "Truncated"}}),
])
async def test_rejected_key_malformed_tool_input_and_truncated_stream_fail_closed(monkeypatch, reply):
    async def open_client(endpoint, settings):
        return httpx.AsyncClient(base_url=endpoint.base_url, transport=httpx.MockTransport(lambda r: reply))

    monkeypatch.setattr(registry, "open_client", open_client)
    endpoint = registry.Endpoint("Custom", "https://api.acme.test/v1", protocol="anthropic")
    convo = providers.start(get_settings(), ChatSetting(model="my-model"), endpoint=endpoint,
                            system="system", messages=[{"role": "user", "content": "hello"}], tools=[], user_id=None)
    assert isinstance(convo, AnthropicCompatibleConversation)

    async def on_text(text):
        pass

    with pytest.raises(HubError):
        await convo.step(on_text)
    assert all(item["role"] != "assistant" for item in convo.messages)
    await convo.close()


def test_embed_with_a_custom_messages_model_keeps_the_store_users_scope(admin, monkeypatch, upstream):  # noqa: F811
    from tests.integration.test_embed import SEEN, chat, connect, shop, sign_in

    helpers.dns(monkeypatch)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-native-key")
    with helpers.source(shop):
        cid, widget = connect(admin)
        add_provider(admin, protocol="anthropic", streaming=False)
        api(admin, "PATCH", f"/connectors/{cid}/chat",
            {"provider": "acme", "model": "my-model"}, expect=200)
        signed = sign_in(admin["client"], widget, "andi@shop.test", "pass-andi-123").json()["data"]
        upstream.fake = Upstream(httpx.Response(200, json=message(content=[{
            "type": "tool_use", "id": "orders", "name": "shop__order__my_orders", "input": {}}], stop="tool_use")),
            httpx.Response(200, json=message("Two orders.")))
        response = chat(admin["client"], widget, signed["session"])
        assert response.status_code == 200 and "Two orders." in response.text
        result = json.loads(upstream.fake.requests[-1].content)["messages"][-1]["content"][0]["content"]
        assert "INV-A1" in result and "INV-B9" not in result
        assert SEEN[-1].headers["authorization"] == "Bearer tok_andi_0123456789"
        assert all(request.headers["x-api-key"] == SECRET for request in upstream.fake.requests)
        assert "tok_andi" not in json.dumps([json.loads(r.content) for r in upstream.fake.requests])


def test_protocol_switch_invalidates_the_cached_catalog(admin, upstream):  # noqa: F811
    provider = add_provider(admin)
    upstream.fake = Upstream(httpx.Response(200, json={"data": [{"id": "openai-model"}]}))
    api(admin, "POST", f"/model-providers/{provider['id']}/test", expect=200)
    changed = api(admin, "PATCH", f"/model-providers/{provider['id']}", {"protocol": "anthropic"}, expect=200).json()["data"]
    assert changed["models"] == [] and changed["checked_at"] is None and changed["status"] == "untested"
    upstream.fake = Upstream(httpx.Response(200, json={"data": [{"id": "messages-model"}]}))
    listing = api(admin, "GET", "/model-providers/acme/models", expect=200).json()["data"]
    assert listing["models"] == [{"id": "messages-model", "label": "messages-model"}]


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
async def test_stopped_messages_never_dispatch_embedded_tool_calls(monkeypatch, stop):
    async def open_client(endpoint, settings):
        return httpx.AsyncClient(base_url=endpoint.base_url, transport=httpx.MockTransport(lambda r: httpx.Response(200, json=message(
            content=[{"type": "tool_use", "id": "unfinished", "name": "run_report", "input": {"source": "projects"}}], stop=stop))))

    monkeypatch.setattr(registry, "open_client", open_client)
    convo = AnthropicCompatibleConversation(get_settings(), ChatSetting(model="my-model"),
        registry.Endpoint("Custom", "https://api.acme.test/v1", protocol="anthropic"), "system", [{"role": "user", "content": "hello"}], [])

    async def on_text(text):
        pass

    step = await convo.step(on_text)
    assert step.stop == stop and step.calls == []
    await convo.close()
