"""Basic Messages API conversations through the same pinned transport as custom OpenAI providers."""

import json

import httpx
from mcp.types import Tool

from app.chat import attachments, registry
from app.chat.providers import (
    MAX_STREAM_BYTES,
    Conversation,
    OnText,
    Result,
    Step,
    ToolCall,
    _provider_error,
    basic_schema,
    wire_name,
    with_files,
)
from app.config import Settings
from app.errors import HubError
from app.persistence.models import ChatSetting


def _unreadable(label: str) -> HubError:
    return HubError("MODEL_ERROR", f"{label} sent an unreadable Messages API answer", 502)


def _message(value, label: str) -> dict:
    if not isinstance(value, dict) or not isinstance(value.get("content"), list) or not isinstance(value.get("stop_reason"), str):
        raise _unreadable(label)
    if "usage" in value and not isinstance(value["usage"], dict):
        raise _unreadable(label)
    for block in value["content"]:
        if not isinstance(block, dict):
            raise _unreadable(label)
        if block.get("type") == "text" and not isinstance(block.get("text"), str):
            raise _unreadable(label)
        if block.get("type") == "tool_use" and (
            not isinstance(block.get("id"), str) or not block["id"]
            or not isinstance(block.get("name"), str) or not block["name"]
            or not isinstance(block.get("input"), dict)
        ):
            raise _unreadable(label)
    return value


async def _read_bytes(response: httpx.Response, label: str) -> bytes:
    raw = bytearray()
    async for chunk in response.aiter_bytes():
        if len(raw) + len(chunk) > MAX_STREAM_BYTES:
            raise HubError("MODEL_ERROR", f"{label} sent an answer that is too large", 502)
        raw.extend(chunk)
    return bytes(raw)


async def read_message(response: httpx.Response, label: str) -> dict:
    raw = await _read_bytes(response, label)
    try:
        return _message(json.loads(raw), label)
    except ValueError as exc:
        raise _unreadable(label) from exc


async def request(settings: Settings, endpoint: registry.Endpoint, body: dict) -> dict:
    """One non-streaming Messages call, also used by the model gateway."""

    try:
        async with await registry.open_client(endpoint, settings) as client:
            async with client.stream("POST", "/messages", json={**body, "stream": False}) as response:
                if response.status_code >= 400:
                    raise _provider_error(response.status_code, await _read_bytes(response, endpoint.label), endpoint.label)
                return await read_message(response, endpoint.label)
    except httpx.HTTPError as exc:
        raise HubError("MODEL_UNREACHABLE", f"{endpoint.label} could not be reached. Try again in a moment.", 502) from exc


class AnthropicCompatibleConversation(Conversation):
    def __init__(self, settings: Settings, config: ChatSetting, endpoint: registry.Endpoint, system: str,
                 messages: list[dict], tools: list[Tool]) -> None:
        self.settings, self.endpoint, self.client = settings, endpoint, None
        self.model, self.max_tokens, self.system = config.model, settings.chat_max_tokens, system
        # A gateway may not take PDF blocks: documents go as their text, images as images.
        self.messages = with_files(messages, lambda text, files: attachments.anthropic_content(text, files, native_pdf=False))
        self.names = {wire_name(tool.name): tool.name for tool in tools}
        shape = basic_schema if endpoint.tool_schema == "basic" else (lambda schema: schema)
        self.tools = [{"name": wire_name(tool.name), "description": tool.description or tool.title or tool.name,
                       "input_schema": shape(tool.input_schema)} for tool in tools]

    async def step(self, on_text: OnText, *, allow_tools: bool = True) -> Step:
        if self.client is None:
            self.client = await registry.open_client(self.endpoint, self.settings)
        body = {"model": self.model, "max_tokens": self.max_tokens, "messages": self.messages,
                "stream": self.endpoint.streaming}
        if self.system:
            body["system"] = self.system
        if self.tools:
            body["tools"] = self.tools
            if not allow_tools:
                body["tool_choice"] = {"type": "none"}
        try:
            async with self.client.stream("POST", "/messages", json=body) as response:
                if response.status_code >= 400:
                    raise _provider_error(response.status_code, await _read_bytes(response, self.endpoint.label), self.endpoint.label)
                if "text/event-stream" in response.headers.get("content-type", ""):
                    message = await self._read_stream(response, on_text)
                else:
                    message = await read_message(response, self.endpoint.label)
                    for block in message["content"]:
                        if block.get("type") == "text":
                            await on_text(block["text"])
        except httpx.HTTPError as exc:
            raise HubError("MODEL_UNREACHABLE", f"{self.endpoint.label} could not be reached. Try again in a moment.", 502) from exc
        content = message["content"]
        self.messages.append({"role": "assistant", "content": content})
        text = "".join(block["text"] for block in content if block.get("type") == "text")
        calls = [ToolCall(block["id"], block["name"], block["input"]) for block in content if block.get("type") == "tool_use"]
        stop = message["stop_reason"]
        if stop in {"max_tokens", "refusal"}:
            return Step(text=text, stop=stop)
        return Step(text=text, calls=calls, stop="tool_use" if calls else "end")

    async def _read_stream(self, response: httpx.Response, on_text: OnText) -> dict:
        blocks, partial = {}, {}
        stop, ended = None, False
        async for line in self._lines(response):
            if not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:].strip())
                if not isinstance(event, dict):
                    raise ValueError
                kind = event.get("type")
                if kind == "error":
                    raise _provider_error(502, line[5:].encode(), self.endpoint.label)
                if kind == "content_block_start":
                    index, block = event["index"], dict(event["content_block"])
                    if type(index) is not int or index < 0 or index in blocks:
                        raise ValueError
                    blocks[index] = block
                    if block.get("type") == "text" and block.get("text"):
                        await on_text(block["text"])
                elif kind == "content_block_delta":
                    block, delta = blocks[event["index"]], event["delta"]
                    if delta["type"] == "text_delta":
                        block["text"] += delta["text"]
                        await on_text(delta["text"])
                    elif delta["type"] == "input_json_delta":
                        partial[event["index"]] = partial.get(event["index"], "") + delta["partial_json"]
                    elif delta["type"] == "thinking_delta":
                        block["thinking"] = block.get("thinking", "") + delta["thinking"]
                    elif delta["type"] == "signature_delta":
                        block["signature"] = block.get("signature", "") + delta["signature"]
                elif kind == "message_delta":
                    stop = event["delta"].get("stop_reason") or stop
                elif kind == "message_stop":
                    ended = True
                    break
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                raise _unreadable(self.endpoint.label) from exc
        if not ended:
            raise _unreadable(self.endpoint.label)
        try:
            for index, raw in partial.items():
                blocks[index]["input"] = json.loads(raw)
        except ValueError as exc:
            raise _unreadable(self.endpoint.label) from exc
        return _message({"content": [blocks[index] for index in sorted(blocks)], "stop_reason": stop}, self.endpoint.label)

    async def _lines(self, response: httpx.Response):
        # Bound the buffer before searching for newlines, including a malformed endless SSE line.
        pending, size = "", 0
        async for chunk in response.aiter_text():
            size += len(chunk.encode("utf-8"))
            if size > MAX_STREAM_BYTES:
                raise HubError("MODEL_ERROR", f"{self.endpoint.label} sent an answer that is too large", 502)
            pending += chunk
            while "\n" in pending:
                line, pending = pending.split("\n", 1)
                yield line.rstrip("\r")
        if pending:
            yield pending.rstrip("\r")

    def add_results(self, results: list[Result]) -> None:
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": item.call_id, "content": item.content, "is_error": item.is_error}
            for item in results]})

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()
