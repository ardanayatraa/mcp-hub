"""The Hub's side of the code sandbox: send a script and the turn's attached files, get its output back."""

import base64

import httpx

from app.errors import HubError

# Jobs run one at a time: a request may wait for others before its own run.
QUEUE_SECONDS = 90


async def run(socket_path: str, code: str, files: list[tuple[str, bytes]], timeout: int) -> dict:
    body = {"code": code, "timeout": timeout,
            "files": [{"name": name, "data": base64.b64encode(data).decode("ascii")} for name, data in files]}
    try:
        async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=socket_path), base_url="http://sandbox",
                                     timeout=timeout + QUEUE_SECONDS) as client:
            response = await client.post("/run", json=body)
    except httpx.TimeoutException as exc:
        raise HubError("SANDBOX_BUSY", "The code sandbox is busy. Try again in a moment.", 503) from exc
    except httpx.HTTPError as exc:
        raise HubError("SANDBOX_UNAVAILABLE", "The code sandbox is not running.", 503) from exc
    try:
        data = response.json()
    except ValueError as exc:
        raise HubError("SANDBOX_UNAVAILABLE", "The code sandbox sent an unreadable answer.", 502) from exc
    if response.status_code == 422:
        raise HubError("VALIDATION_FAILED", str(data.get("error") or "The sandbox refused the code"), 422)
    if response.status_code != 200 or not isinstance(data, dict):
        raise HubError("SANDBOX_UNAVAILABLE", "The code sandbox could not run the code.", 502)
    return data
