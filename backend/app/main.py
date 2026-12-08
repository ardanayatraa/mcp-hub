"""FastAPI admin API and mounted official MCP Streamable HTTP app."""

import asyncio
import logging
import re
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from app import __version__
from app.api import chat, files, gateway
from app.api import embed as embed_public
from app.api import enrollments as pairing
from app.api.v1 import (
    access,
    activity,
    assistant,
    auth,
    connectors,
    enrollments,
    hub_settings,
    modules,
    openapi,
    profiles,
    providers,
    skills,
    system,
    tools,
)
from app.api.v1 import embed as embed_admin
from app.chat.attachments import MAX_BODY_BYTES as EMBED_TURN_BYTES
from app.config import get_settings
from app.errors import HubError
from app.mcp.server import build_mcp_server, transport_security
from app.persistence.session import assert_schema_current, init_engine, open_session
from app.security.audit import SafeJSONFormatter
from app.security.crypto import keyring

logger = logging.getLogger("hub")


class BodyLimitMiddleware:
    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        limit = self.max_bytes if path.startswith("/mcp") else min(self.max_bytes, get_settings().max_payload_bytes)
        # An embedded chat message may carry attached files (photos, PDFs, sheets).
        if EMBED_TURN.match(path):
            limit = EMBED_TURN_BYTES
        headers = dict(scope.get("headers", []))
        declared = headers.get(b"content-length", b"")
        messages, size = [], 0
        oversized = declared.isdigit() and int(declared) > limit
        while not oversized:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > limit:
                oversized = True
                break
            messages.append(message)
            if not message.get("more_body", False):
                break
        if oversized:
            response = JSONResponse(
                {"success": False, "error": {"code": "PAYLOAD_TOO_LARGE", "message": "Request body is too large"}},
                status_code=413,
            )
            return await response(scope, receive, send)
        async def replay():
            return messages.pop(0) if messages else await receive()
        return await self.app(scope, replay, send)


# FastAPI's API explorer, served in development only; its page loads scripts from a CDN.
DOCS_PATHS = {"/docs", "/docs/oauth2-redirect", "/redoc"}
EMBED_PAGE = re.compile(r"^/api/embed/v1/w/[^/]+$")
EMBED_TURN = re.compile(r"^/api/embed/v1/w/[^/]+/turn$")
# Endpoints called with a client key or a pairing code: they tell the caller the Hub's version.
CLIENT_PATHS = ("/mcp", "/chat/", "/gateway/", "/api/connect/")
# Probes call these by the container's own address, which is not a public host name.
PROBE_PATHS = {"/health", "/ready"}


class HostCheckMiddleware:
    """Refuse requests whose Host is not in ALLOWED_HOSTS (DNS rebinding, poisoned links).

    /mcp keeps the MCP SDK's own check against the same list; the probes are exempt.
    """

    def __init__(self, app, hosts: list[str]) -> None:
        self.app = app
        self.exact = {host.lower() for host in hosts}
        self.any_port = {host.lower() for host in hosts if ":" not in host}

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "") if scope["type"] == "http" else ""
        if scope["type"] != "http" or path in PROBE_PATHS or path == "/mcp" or path.startswith("/mcp/"):
            return await self.app(scope, receive, send)
        host = dict(scope.get("headers", [])).get(b"host", b"").decode("latin-1").strip().lower()
        if host not in self.exact and host.rsplit(":", 1)[0] not in self.any_port:
            response = JSONResponse({"success": False, "error": {"code": "INVALID_HOST", "message": "Host is not allowed"}},
                                    status_code=400)
            return await response(scope, receive, send)
        return await self.app(scope, receive, send)


class RuntimeSettingsMiddleware:
    """Pick up settings changed in the admin UI by another Hub process, at most every few seconds."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            from app.services import runtime_settings

            runtime_settings.refresh(get_settings())
        return await self.app(scope, receive, send)


class SecurityHeaderMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        # The embedded chat page is framed by the sites its admin allows (its own CSP says which).
        if not EMBED_PAGE.match(request.url.path):
            response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        # The backend answers JSON and event streams only; nothing it sends may run, load or be framed.
        if request.url.path not in DOCS_PATHS:
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        # Apps' servers learn which Hub release answers them (the Laravel package's doctor checks it).
        # Public probes and the admin console do not advertise it.
        if request.url.path.startswith(CLIENT_PATHS) and response.status_code != 401:
            response.headers["X-Hub-Version"] = __version__
        if get_settings().cookie_secure:  # served over HTTPS
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


def _purge_once(retention_days: int) -> dict:
    from app.services.backup import purge_expired

    db = open_session()
    try:
        removed = purge_expired(db, retention_days)
        db.commit()
        return removed
    finally:
        db.close()


async def _housekeeping(interval_hours: int) -> None:
    """Remove expired audit rows, sessions, MFA challenges and memories on a schedule (0 = never).

    Each process runs it; the deletes are idempotent, so several workers only repeat a no-op.
    """

    if interval_hours <= 0:
        return
    await asyncio.sleep(300)  # let the process settle; restarts do not purge in a burst
    while True:
        try:
            removed = await asyncio.to_thread(_purge_once, get_settings().audit_retention_days)
            logger.info("purge_expired", extra={"count": sum(removed.values())})
        except Exception as exc:  # noqa: BLE001 - a failed run waits for the next one
            logger.warning("purge_failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(interval_hours * 3600)


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    for handler in logging.getLogger().handlers:
        handler.setFormatter(SafeJSONFormatter())
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            handler.setFormatter(SafeJSONFormatter())
    if settings.secret_encryption_key:
        keyring(settings.secret_encryption_key)  # a malformed current or previous key stops the start, not a request
    assert_schema_current(init_engine(settings.database_url))
    from app.services import runtime_settings
    runtime_settings.refresh(settings, force=True)  # values saved in the admin UI win over the environment
    mcp = build_mcp_server(settings)
    mcp_app = mcp.streamable_http_app(
        json_response=True,
        stateless_http=True,
        transport_security=transport_security(settings),
        max_request_body_size=2 * 1024 * 1024,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # The mounted SDK app does not receive the parent lifespan, so this process
        # owns the one allowed session_manager.run() call. Tools are read per request.
        housekeeping = asyncio.create_task(_housekeeping(settings.purge_interval_hours))
        try:
            async with mcp.session_manager.run():
                yield
        finally:
            housekeeping.cancel()
            with suppress(asyncio.CancelledError):
                await housekeeping

    # The API map is for developers: staging and production do not publish it.
    explorer = settings.environment == "dev"
    app = FastAPI(title="MCP Hub", version=__version__, lifespan=lifespan, docs_url="/docs" if explorer else None,
                  redoc_url="/redoc" if explorer else None, openapi_url="/openapi.json" if explorer else None)
    app.state.mcp = mcp
    app.add_middleware(HostCheckMiddleware, hosts=settings.host_list)
    app.add_middleware(SecurityHeaderMiddleware)
    app.add_middleware(BodyLimitMiddleware, max_bytes=max(settings.max_payload_bytes, 2 * 1024 * 1024))
    app.add_middleware(RuntimeSettingsMiddleware)

    @app.exception_handler(HubError)
    async def _hub_error(_request: Request, exc: HubError):
        return JSONResponse(
            {"success": False, "error": {"code": exc.code, "message": exc.message}},
            status_code=exc.status_code,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, _exc: RequestValidationError):
        return JSONResponse(
            {"success": False, "error": {"code": "VALIDATION_FAILED", "message": "Request is invalid"}},
            status_code=422,
        )

    @app.exception_handler(Exception)
    async def _unexpected(_request: Request, exc: Exception):
        if isinstance(exc, StarletteHTTPException):
            return JSONResponse(
                {"success": False, "error": {"code": "HTTP_ERROR", "message": "Request was rejected"}},
                status_code=exc.status_code,
            )
        logger.error("unhandled", extra={"error_type": type(exc).__name__})
        return JSONResponse(
            {"success": False, "error": {"code": "INTERNAL", "message": "The request could not be completed"}},
            status_code=500,
        )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        try:
            db = open_session()
        except RuntimeError:
            return JSONResponse({"status": "not_ready"}, status_code=503)
        try:
            db.execute(text("SELECT 1"))
            from app.security.rate_limit import check_backend
            check_backend()
        except Exception:
            return JSONResponse({"status": "not_ready"}, status_code=503)
        finally:
            db.close()
        return {"status": "ready"}

    for module in (auth, connectors, embed_admin, enrollments, modules, openapi, profiles, tools, skills, providers, access, activity, system, assistant, hub_settings):
        app.include_router(module.router, prefix="/api/admin/v1")
    # Called by apps' servers with a client key, like /mcp.
    app.include_router(chat.router)
    # The embedded chat other websites show (loader, widget page and its own API).
    app.include_router(embed_public.router)
    # Files the chat assistant made (PDF reports), by their secret link.
    app.include_router(files.router)
    app.include_router(gateway.router)
    app.include_router(pairing.router)
    # Mount last so /api and /health stay reachable. The SDK app serves /mcp.
    app.mount("/", mcp_app)
    return app


app = create_app()
