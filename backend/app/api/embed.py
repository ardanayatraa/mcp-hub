"""The embedded chat other websites show: the loader script, the widget page and its API.

The page runs inside an iframe on the sites an admin allows (CSP frame-ancestors), so a visitor's
sign-in form and session stay out of reach of the host page's scripts. The widget talks to this
API from the Hub's own origin with a bearer session; no cookies are used.
"""

import secrets
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from app.api.chat import read_body, stream_turn
from app.api.v1.common import client_host, ok
from app.chat import attachments, engine
from app.chat import settings as chat_settings
from app.config import get_settings
from app.errors import HubError
from app.persistence.session import open_session
from app.security.rate_limit import hit
from app.services import embed, embed_actions, embed_history

router = APIRouter(prefix="/api/embed/v1", tags=["embed"])
ASSETS = Path(__file__).with_name("embed_assets")


@lru_cache(maxsize=4)
def _asset(name: str) -> str:
    return (ASSETS / name).read_text(encoding="utf-8")


def public_base() -> str:
    url = get_settings().mcp_public_url.rstrip("/")
    return url[: -len("/mcp")] if url.endswith("/mcp") else url


def _bearer(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


@router.get("/embed.js")
def loader():
    return Response(_asset("embed.js"), media_type="application/javascript; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=300"})


@router.get("/w/{public_id}")
def page(public_id: str):
    db = open_session()
    try:
        widget, _application, _connector = embed.public_widget(db, public_id)
        ancestors = embed.frame_ancestors(widget)
    except HubError:
        return HTMLResponse("<!doctype html><meta charset=utf-8><title>Chat</title><p>This chat is not available.</p>",
                            status_code=404, headers={"Content-Security-Policy": "default-src 'none'; frame-ancestors *"})
    finally:
        db.close()
    nonce = secrets.token_urlsafe(18)
    html = (_asset("widget.html").replace("{{NONCE}}", nonce).replace("{{WIDGET}}", public_id)
            .replace("{{CSS}}", _asset("widget.css")).replace("{{JS}}", _asset("widget.js")))
    csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; "
           f"img-src 'self' data:; frame-src blob:; base-uri 'none'; form-action 'none'; "
           f"frame-ancestors {ancestors}")
    return HTMLResponse(html, headers={"Content-Security-Policy": csp})


@router.get("/w/{public_id}/config")
def config(public_id: str, request: Request):
    settings = get_settings()
    db = open_session()
    try:
        widget, application, connector = embed.public_widget(db, public_id)
        public = embed.is_public(widget, connector)
        signed = None if public else embed.resolve_session(db, widget, _bearer(request), settings)
        guest = embed.guest_claims(widget, _bearer(request), settings) if public else None
        chat = chat_settings.setting(db, application.id)
        # Administrators get the admin settings inside this same embed; the role is checked again on every turn.
        profile = embed.stored_profile(db, widget, application, connector, signed.link) if signed else widget
        caller = (embed.guest_caller(application, connector, widget, guest) if guest
                  else embed.caller_for(application, connector, signed, profile) if signed else None)
        body = {
            "app": application.name, "title": widget.title or application.name, "accent": widget.accent,
            "position": widget.position, "available": bool(chat.enabled and connector.status == "active"),
            "welcome_message": chat.welcome_message, "suggestions": list(chat.suggestions or []),
            "skills": engine.public_config(db, caller)["skills"] if caller else [],
            "sign_in": embed.sign_in_form(connector, widget),
            "audience": profile.audience, "allow_actions": bool(caller and caller.can_write),
            "access_mode": "public" if public else "form" if embed.sign_in_form(connector, widget) else "token",
            "user": {"name": None, "preview": False, "guest": True} if guest
                    else {"name": signed.name, "preview": signed.admin_id is not None} if signed else None,
            # Signed-in users (not an admin preview) get their conversations saved to continue later.
            "history": bool(signed and signed.admin_id is None),
            # Signed-in users may attach photos and documents to a message.
            "attachments": {"max_files": attachments.MAX_FILES, "max_bytes": attachments.MAX_FILE_BYTES,
                            "types": sorted(attachments.IMAGES | attachments.TEXTS | {attachments.PDF, attachments.SHEET})}
            if signed else None,
        }
        allowed = list(widget.allowed_origins or [])
        db.commit()
    finally:
        db.close()
    response = ok(body)
    response.headers["Cache-Control"] = "no-store"
    origin = request.headers.get("origin")
    # The loader on an allowed site reads the colour and side for its button; nothing private is here.
    if origin and origin in allowed:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    return response


@router.post("/w/{public_id}/guest-session")
def guest_session(public_id: str, request: Request):
    settings = get_settings()
    db = open_session()
    try:
        widget, _application, connector = embed.public_widget(db, public_id)
        if not embed.is_public(widget, connector):
            raise HubError("SIGN_IN_REQUIRED", "This chat requires a user account", 401)
        hit(f"embed-guest-session:{widget.id}:{client_host(request)}", 30, 600)
        session = embed.guest_session(widget, settings, _bearer(request))
    finally:
        db.close()
    response = ok({"session": session, "expires_in": embed.GUEST_SECONDS})
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/w/{public_id}/sign-in")
async def sign_in(public_id: str, request: Request):
    body = await read_body(request)
    settings = get_settings()
    db = open_session()
    try:
        widget, application, connector = embed.public_widget(db, public_id)
        if embed.is_public(widget, connector):
            raise HubError("VALIDATION_FAILED", "This public chat does not require a login", 422)
        hit(f"embed-sign-in:{widget.id}:{client_host(request)}", 10, 600)
        result = await embed.sign_in(db, widget, application, connector,
                                     body.get("fields") if isinstance(body, dict) else None, settings)
        db.commit()
    finally:
        db.close()
    return ok(result)


@router.post("/w/{public_id}/sign-in-token")
async def sign_in_token(public_id: str, request: Request):
    """The host page is already signed in to the app and hands its user's app token to the widget."""

    body = await read_body(request)
    settings = get_settings()
    db = open_session()
    try:
        widget, application, connector = embed.public_widget(db, public_id)
        if embed.is_public(widget, connector):
            raise HubError("VALIDATION_FAILED", "This public chat does not require a user token", 422)
        hit(f"embed-sign-in:{widget.id}:{client_host(request)}", 30, 600)
        result = await embed.sign_in_with_token(db, widget, application, connector,
                                                body.get("token") if isinstance(body, dict) else None, settings)
        db.commit()
    finally:
        db.close()
    return ok(result)


@router.post("/w/{public_id}/sign-out")
def sign_out(public_id: str, request: Request):
    db = open_session()
    try:
        widget, application, _connector = embed.public_widget(db, public_id)
        embed.sign_out(db, widget, application, _bearer(request), get_settings())
        db.commit()
    finally:
        db.close()
    return ok({"signed_out": True})


@router.post("/w/{public_id}/turn")
async def turn(public_id: str, request: Request):
    body = await read_body(request)
    settings = get_settings()
    db = open_session()
    try:
        widget, application, connector = embed.public_widget(db, public_id)
        signed = None
        if embed.is_public(widget, connector):
            guest = embed.guest_claims(widget, _bearer(request), settings)
            if guest is None:
                raise HubError("GUEST_SESSION_REQUIRED", "Reopen this public chat to continue", 401)
            caller = embed.guest_caller(application, connector, widget, guest)
            subject = embed.guest_subject(widget, client_host(request), settings)
        else:
            signed = embed.resolve_session(db, widget, _bearer(request), settings)
            if signed is None:
                raise HubError("SIGN_IN_REQUIRED", f"Sign in to {application.name} to chat", 401)
            profile = await embed.profile_for(db, widget, application, connector, signed, settings)
            caller = embed.caller_for(application, connector, signed, profile)
            subject = f"embed:{signed.link.id}"
        request_body = {key: body.get(key) for key in ("message", "history", "locale", "skill", "skill_arguments",
                                                       "attachments") if key in body} \
            if isinstance(body, dict) else body
        # Only signed-in users may attach files: a public visitor could upload anything at the app's cost.
        if isinstance(request_body, dict) and request_body.get("attachments") and signed is None:
            raise HubError("PERMISSION_DENIED", "Sign in to attach files", 403)
        # Once the user has decided every change card of an answer, the widget lets the assistant check them and
        # carry on with its plan. The note comes from the stored actions; the page only names which ones.
        after_action = body.get("after_action") if isinstance(body, dict) else None
        if after_action is not None:
            if signed is None:
                raise HubError("SIGN_IN_REQUIRED", f"Sign in to {application.name} to chat", 401)
            request_body = {key: value for key, value in request_body.items() if key in ("history", "locale")}
            request_body["message"] = embed_actions.followup(db, widget, connector, signed, after_action, settings)
        # A signed-in user's conversation is saved; when they continue one, its saved messages are the history.
        owner = embed_history.owner_for(settings, signed.link) if signed and signed.admin_id is None else None
        conversation_id = body.get("conversation_id") if isinstance(body, dict) else None
        if owner and conversation_id is not None:
            saved = embed_history.find(db, widget, owner, conversation_id)
            request_body["history"] = embed_history.messages(settings, saved)
        prepared = await engine.Turn(db, caller, engine.parse_request(request_body), None, settings,
                                     user_token=signed.token if signed else None, subject=subject,
                                     extra_instructions=(profile if signed else widget).instructions,
                                     pending_action=(lambda name, arguments: embed_actions.prepare(db, widget, profile, signed, caller, name, arguments, settings))
                                     if signed and caller.can_write else None,
                                     continuing=after_action is not None).prepare()
        if signed is not None:
            # The app refused the stored token: it is dead for everyone, so an admin preview ends it too and the
            # user stops being listed as signed in.
            link_id = signed.link.id
            prepared.on_unauthorized = lambda session: embed.end_link(session, link_id)
        if owner:
            said = "" if after_action is not None else " ".join(filter(None, [
                prepared.request.message or (f"/{prepared.request.skill}" if prepared.request.skill else ""),
                attachments.marker(prepared.attachments)]))

            def save(session, result: dict) -> dict:
                saved_id = embed_history.remember(session, settings, widget, owner, conversation_id, said,
                                                  result.get("text") or "", result.get("files"))
                session.commit()
                return {"conversation_id": saved_id}

            prepared.on_complete = save
    except BaseException:
        db.close()
        raise
    return stream_turn(db, prepared, public=signed is None or signed.admin_id is None)


def _history_owner(db, widget, request: Request, settings) -> str:
    signed = embed.resolve_session(db, widget, _bearer(request), settings)
    if signed is None or signed.admin_id is not None:
        raise HubError("SIGN_IN_REQUIRED", "Sign in to see your conversations", 401)
    return embed_history.owner_for(settings, signed.link)


@router.get("/w/{public_id}/conversations")
def conversations(public_id: str, request: Request):
    settings = get_settings()
    db = open_session()
    try:
        widget, _application, _connector = embed.public_widget(db, public_id)
        owner = _history_owner(db, widget, request, settings)
        listed = embed_history.listing(db, settings, widget, owner)
        db.commit()
    finally:
        db.close()
    response = ok({"conversations": listed})
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/w/{public_id}/conversations/{conversation_id}")
def conversation(public_id: str, conversation_id: str, request: Request):
    settings = get_settings()
    db = open_session()
    try:
        widget, _application, _connector = embed.public_widget(db, public_id)
        owner = _history_owner(db, widget, request, settings)
        shown = embed_history.view(settings, embed_history.find(db, widget, owner, conversation_id))
        db.commit()
    finally:
        db.close()
    response = ok(shown)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.delete("/w/{public_id}/conversations/{conversation_id}")
def delete_conversation(public_id: str, conversation_id: str, request: Request):
    settings = get_settings()
    db = open_session()
    try:
        widget, _application, _connector = embed.public_widget(db, public_id)
        owner = _history_owner(db, widget, request, settings)
        embed_history.remove(db, widget, owner, conversation_id)
        db.commit()
    finally:
        db.close()
    return ok({"deleted": True})


@router.post("/w/{public_id}/actions/{action_id}")
async def decide_action(public_id: str, action_id: str, request: Request):
    body = await read_body(request)
    if not isinstance(body, dict) or set(body) != {"decision"}:
        raise HubError("VALIDATION_FAILED", "Send only the confirmation decision", 422)
    settings = get_settings()
    db = open_session()
    try:
        widget, application, connector = embed.public_widget(db, public_id)
        signed = embed.resolve_session(db, widget, _bearer(request), settings)
        if signed is None:
            raise HubError("SIGN_IN_REQUIRED", "Sign in as an administrator to review this action", 401)
        hit(f"embed-action:{signed.link.id}", 30, 60)
        profile = await embed.profile_for(db, widget, application, connector, signed, settings)
        result = await embed_actions.decide(db, widget, profile, application, connector, signed, action_id,
                                            body.get("decision") if isinstance(body, dict) else None, settings)
        return ok(result)
    finally:
        db.close()
