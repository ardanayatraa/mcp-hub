"""Downloads of files the chat assistant made, by the secret link shown in the chat."""

from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app.api.v1.common import client_host
from app.chat import documents
from app.errors import HubError
from app.persistence.session import open_session
from app.security.rate_limit import hit

router = APIRouter(prefix="/api/files/v1", tags=["files"])
GONE = "This download link has expired. Ask the assistant to make the report again."


@router.get("/{token}")
def download(token: str, request: Request):
    try:
        hit(f"file-download:{client_host(request)}", 60, 60)
    except HubError:
        return JSONResponse({"success": False, "error": {"code": "RATE_LIMITED", "message": "Too many downloads. Try again in a minute."}},
                            status_code=429)
    with open_session() as db:
        row = documents.find(db, token)
        if row is None:
            return JSONResponse({"success": False, "error": {"code": "FILE_EXPIRED", "message": GONE}}, status_code=404,
                                headers={"Cache-Control": "no-store"})
        content, filename, media_type = row.content, row.filename, row.media_type
    return Response(content, media_type=media_type, headers={
        "Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    })
