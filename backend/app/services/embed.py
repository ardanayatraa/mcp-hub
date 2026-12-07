"""The chat an app embeds in other websites, with public or per-user access.

A widget belongs to one app. A visitor signs in to the app inside the widget; the Hub posts the
sign-in form to the app's login endpoint, keeps the token it returns (encrypted) and gives the
widget a random session id. Every chat turn then calls the app with that user's token, so the app
itself decides what each user may read. Admins can preview the widget as a signed-in user from
the Chat Agent page; those previews are read-only, short-lived and audited as the admin.
Explicitly published public APIs instead use signed guest sessions, read-only tools and
per-client quotas, without collecting account credentials or creating stored user links.
"""

import base64
import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.connectors.http_adapter import execute_request, join_url
from app.connectors.user_credential import signs_in_users
from app.errors import HubError
from app.ids import as_utc, new_id, new_trace_id, utcnow
from app.persistence.models import (
    AdminUser,
    Application,
    ChatSetting,
    Connector,
    EmbedLink,
    EmbedWidget,
    ServiceIdentity,
)
from app.security.audit import record_audit
from app.security.clients import READ_SCOPE, WRITE_SCOPE, Caller
from app.security.crypto import decrypt_secret, encrypt_secret

SESSION_PREFIX = "es_"
GUEST_PREFIX = "eg_"
GUEST_SECONDS = 86400
PREVIEW_PREFIX = "sim."
PREVIEW_SECONDS = 1800
ACCENT_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
PUBLIC_ID_RE = re.compile(r"^w_[A-Za-z0-9_-]{8,36}$")
TOOL_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,79}$")
MAX_ORIGINS = 20
MAX_FIELD = 300


@dataclass
class EmbedCaller(Caller):
    """A read-only caller for one signed-in widget user, or for an admin previewing as them."""

    link_id: str = ""
    admin_id: str | None = None

    @property
    def actor_ref(self) -> str:
        return f"admin:{self.admin_id}" if self.admin_id else f"embed:{self.link_id}"

    def allows(self, tool_name: str) -> bool:
        # Memory needs to know who the user is, across sign-ins; an admin preview never touches it.
        if tool_name in {"recall_memory", "save_memory", "forget_memory"} and not self.memory_subject:
            return False
        return super().allows(tool_name)


@dataclass
class SignedIn:
    link: EmbedLink
    token: str
    name: str | None
    admin_id: str | None = None


@dataclass
class GuestCaller(Caller):
    visitor: str = ""

    @property
    def actor_ref(self) -> str:
        return f"embed-guest:{self.application.id}:{self.visitor}"

    def allows(self, tool_name: str) -> bool:
        return tool_name not in {"recall_memory", "save_memory", "forget_memory"} and super().allows(tool_name)

    def allows_module(self, module_key: str) -> bool:
        # Visitors read only what is published to them: the whole API when it is public, otherwise the
        # endpoints marked public.
        resource = ((self.connector.custom_spec or {}).get("resources") or {}).get(module_key, {}) if self.connector else {}
        audience = resource.get("audience", "both")
        allowed = {"both", "customer", "public"} if public_chat(self.connector) else {"public"}
        return audience in allowed and (self.profile is None or module_key in (self.profile.modules or []))


def public_resources(connector: Connector | None) -> bool:
    """Some endpoints are marked readable by visitors who have not signed in."""

    resources = ((connector.custom_spec or {}).get("resources") or {}) if connector else {}
    return any(isinstance(item, dict) and item.get("audience") == "public" for item in resources.values())


def public_chat(connector: Connector | None) -> bool:
    """Public access is an explicit publication choice, separate from the API's credentials."""

    return bool(connector and connector.connector_type == "custom_api" and connector.auth_type == "none"
                and not signs_in_users(connector) and (connector.custom_spec or {}).get("public_chat") is True)


def _guest_digest(settings: Settings, raw: str) -> str:
    key = hmac.new(settings.session_signing_key.encode(), b"embed-public-guest", hashlib.sha256).digest()
    return base64.urlsafe_b64encode(hmac.new(key, raw.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def guest_claims(widget: EmbedWidget, token: str | None, settings: Settings) -> dict | None:
    if not isinstance(token, str) or not token.startswith(GUEST_PREFIX) or len(token) > 2048:
        return None
    raw, _, digest = token[len(GUEST_PREFIX):].partition(".")
    if not raw or not hmac.compare_digest(digest.encode(), _guest_digest(settings, raw).encode()):
        return None
    try:
        claims = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    except (ValueError, UnicodeDecodeError):
        return None
    now = int(utcnow().timestamp())
    if not isinstance(claims, dict) or claims.get("widget") != widget.public_id \
            or not isinstance(claims.get("visitor"), str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,40}", claims["visitor"]) \
            or type(claims.get("exp")) is not int or not now < claims["exp"] <= now + GUEST_SECONDS:
        return None
    return claims


def guest_session(widget: EmbedWidget, settings: Settings, existing: str | None = None) -> str:
    if guest_claims(widget, existing, settings):
        return existing
    claims = {"widget": widget.public_id, "visitor": secrets.token_urlsafe(18),
              "exp": int(utcnow().timestamp()) + GUEST_SECONDS}
    raw = base64.urlsafe_b64encode(json.dumps(claims, separators=(",", ":")).encode()).decode().rstrip("=")
    return f"{GUEST_PREFIX}{raw}.{_guest_digest(settings, raw)}"


def guest_caller(application: Application, connector: Connector, widget: EmbedWidget, claims: dict) -> GuestCaller:
    identity = ServiceIdentity(id="embed-public", name="Public embedded chat", token_hash="", app_id=application.id,
                               scopes=[READ_SCOPE], allowed_tools=widget.allowed_tools)
    return GuestCaller(identity, application, connector, audience="public", allowed_skills=widget.allowed_skills,
                       visitor=claims["visitor"])


def guest_subject(widget: EmbedWidget, client: str, settings: Settings) -> str:
    # Keep anonymous quotas stable when a browser discards its guest token; never send or log the IP.
    value = hmac.new(settings.session_signing_key.encode(), f"public-chat:{widget.id}:{client}".encode(), hashlib.sha256).hexdigest()
    return f"embed-public:{widget.id}:{value}"


def _new_public_id() -> str:
    return "w_" + secrets.token_urlsafe(15).replace("-", "a").replace("_", "b")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _dig(document, path: str):
    node = document
    for part in filter(None, path.split(".")):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _origin(value, settings: Settings) -> str:
    if not isinstance(value, str):
        raise HubError("VALIDATION_FAILED", "Each allowed site must be an address such as https://www.example.com", 422)
    parts = urlsplit(value.strip().rstrip("/"))
    schemes = {"https", "http"} if settings.allow_insecure_http else {"https"}
    if parts.scheme not in schemes or not parts.hostname or parts.path or parts.query or parts.fragment \
            or parts.username or parts.password or "*" in value:
        raise HubError("VALIDATION_FAILED", "Each allowed site must be only a scheme and host, such as https://www.example.com",
                       422)
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{parts.hostname.lower()}{port}"


# ---- widgets (admin) ------------------------------------------------------------------------------

def audience_value(value: str) -> str:
    # public and customer are the two embeds (visitors, and signed-in users); admin holds the settings that
    # administrators get inside the sign-in embed.
    if value not in {"public", "customer", "admin"}:
        raise HubError("VALIDATION_FAILED", "Audience must be public, customer or admin", 422)
    return value


def admin_identity_configured(connector: Connector | None) -> bool:
    auth = ((connector.custom_spec or {}).get("admin_auth") or {}) if connector else {}
    return bool(auth.get("me_path") and auth.get("role_path") and auth.get("admin_roles"))


def auth_for(widget: EmbedWidget, connector: Connector) -> dict:
    """How users sign in to this widget. The sign-in embed takes the user sign-in, or the admin one when the app
    only signs in administrators."""

    spec = connector.custom_spec or {}
    if widget.audience == "admin":
        return spec.get("admin_auth") or {}
    if widget.audience == "public":
        return {}
    return spec.get("user_auth") or spec.get("admin_auth") or {}


def _auth_url(connector: Connector, auth: dict, path: str) -> str:
    key = auth.get("source")
    source = ((connector.custom_spec or {}).get("sources") or {}).get(key) if isinstance(key, str) else None
    if key and (source is None or source.get("auth") != "user_token"):
        raise HubError("PERMISSION_DENIED", "The authentication API source is not configured", 403)
    return join_url(source["base_url"] if source else connector.base_url, path)


def is_public(widget: EmbedWidget, connector: Connector) -> bool:
    return widget.audience == "public"


def access_configured(widget: EmbedWidget, connector: Connector | None) -> bool:
    if connector is None:
        return False
    if widget.audience == "public":
        # Visitors never use the connection's own credential, so a public embed needs an API without one.
        return public_chat(connector) or (connector.connector_type == "custom_api" and connector.auth_type == "none"
                                          and public_resources(connector))
    if widget.audience == "admin":
        return admin_identity_configured(connector)
    return signs_in_users(connector) or admin_identity_configured(connector)


def widget_for(db: Session, application: Application, audience: str = "customer") -> EmbedWidget | None:
    return db.scalar(select(EmbedWidget).where(EmbedWidget.app_id == application.id,
                                              EmbedWidget.audience == audience_value(audience)))


def ensure_widget(db: Session, application: Application, audience: str = "customer") -> EmbedWidget:
    widget = widget_for(db, application, audience)
    if widget is None:
        widget = EmbedWidget(id=new_id(), app_id=application.id, audience=audience_value(audience), public_id=_new_public_id(),
                             enabled=False, allowed_origins=[],
                             title=(application.name + (" · Admin" if audience == "admin" else ""))[:80])
        db.add(widget)
        db.flush()
    return widget


def _active_links(db: Session, widget: EmbedWidget):
    now = utcnow()
    return [link for link in db.scalars(select(EmbedLink).where(EmbedLink.widget_id == widget.id,
                                                                  EmbedLink.revoked_at.is_(None))
                                        .order_by(EmbedLink.created_at.desc()).limit(500))
            if as_utc(link.expires_at) > now]


def widget_view(db: Session, widget: EmbedWidget, application: Application, connector: Connector | None,
                public_url: str) -> dict:
    chat = db.get(ChatSetting, application.id)
    base = public_url.rstrip("/")
    script = f"{base}/api/embed/v1/embed.js"
    return {
        "public_id": widget.public_id, "enabled": widget.enabled, "allowed_origins": list(widget.allowed_origins or []),
        "audience": widget.audience, "instructions": widget.instructions, "allowed_skills": widget.allowed_skills,
        "allow_actions": widget.allow_actions,
        "title": widget.title, "accent": widget.accent, "position": widget.position, "session_days": widget.session_days,
        # The admin row is settings for administrators inside the sign-in embed: it has no snippet of its own.
        "page_url": None if widget.audience == "admin" else f"{base}/api/embed/v1/w/{widget.public_id}",
        "snippet": None if widget.audience == "admin" else f'<script src="{script}" data-widget="{widget.public_id}" async></script>',
        "ready": {"user_sign_in": bool(connector and auth_for(widget, connector)),
                  "public_chat": bool(connector and is_public(widget, connector) and access_configured(widget, connector)),
                  "admin_sign_in": admin_identity_configured(connector),
                  "access_configured": access_configured(widget, connector), "chat_enabled": bool(chat and chat.enabled),
                  "app_active": bool(connector and connector.status == "active")},
        "signed_in_users": len(_active_links(db, widget)),
        "allowed_tools": widget.allowed_tools,
        "updated_at": as_utc(widget.updated_at).isoformat(),
    }


def update_widget(db: Session, admin: AdminUser, widget: EmbedWidget, application: Application,
                  connector: Connector | None, payload, settings: Settings) -> None:
    if not isinstance(payload, dict):
        raise HubError("VALIDATION_FAILED", "Request body must be an object", 422)
    unknown = set(payload) - {"enabled", "allowed_origins", "title", "accent", "position", "session_days", "allowed_tools",
                              "instructions", "allowed_skills", "allow_actions"}
    if unknown:
        raise HubError("VALIDATION_FAILED", f"Unknown setting: {sorted(unknown)[0]}", 422)
    if "instructions" in payload:
        value = payload["instructions"]
        if not isinstance(value, str) or len(value) > 4000:
            raise HubError("VALIDATION_FAILED", "Assistant instructions must be at most 4000 characters", 422)
        from app.privacy.pii_inspector import tree_contains_pii
        if tree_contains_pii(value):
            raise HubError("PII_DETECTED", "Assistant instructions contain personal data or a credential", 422)
        widget.instructions = value.strip()
    if "allowed_skills" in payload:
        value = payload["allowed_skills"]
        if value is not None and (not isinstance(value, list) or len(value) > 100
                                  or not all(isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_]{1,63}", key) for key in value)):
            raise HubError("VALIDATION_FAILED", "Allowed skills must list skill keys or be null", 422)
        widget.allowed_skills = None if value is None else sorted(set(value))
    if "allow_actions" in payload:
        if type(payload["allow_actions"]) is not bool or (payload["allow_actions"] and widget.audience != "admin"):
            raise HubError("VALIDATION_FAILED", "Only the admin assistant may enable actions", 422)
        widget.allow_actions = payload["allow_actions"]
    if "allowed_origins" in payload:
        origins = payload["allowed_origins"]
        if not isinstance(origins, list) or len(origins) > MAX_ORIGINS:
            raise HubError("VALIDATION_FAILED", f"List at most {MAX_ORIGINS} sites", 422)
        widget.allowed_origins = list(dict.fromkeys(_origin(item, settings) for item in origins))
    if "title" in payload:
        title = payload["title"]
        if not isinstance(title, str) or len(title.strip()) > 80:
            raise HubError("VALIDATION_FAILED", "Title must be text of at most 80 characters", 422)
        widget.title = title.strip()
    if "accent" in payload:
        if not isinstance(payload["accent"], str) or not ACCENT_RE.match(payload["accent"]):
            raise HubError("VALIDATION_FAILED", "Colour must look like #2563eb", 422)
        widget.accent = payload["accent"].lower()
    if "position" in payload:
        if payload["position"] not in ("left", "right"):
            raise HubError("VALIDATION_FAILED", "Position must be left or right", 422)
        widget.position = payload["position"]
    if "session_days" in payload:
        days = payload["session_days"]
        if type(days) is not int or not 1 <= days <= 90:
            raise HubError("VALIDATION_FAILED", "Sessions last 1 to 90 days", 422)
        widget.session_days = days
    if "allowed_tools" in payload:
        tools = payload["allowed_tools"]
        if tools is not None and (not isinstance(tools, list) or len(tools) > 300
                                  or not all(isinstance(name, str) and TOOL_NAME_RE.match(name) for name in tools)):
            raise HubError("VALIDATION_FAILED", "Choose the tools by name, or null for every tool", 422)
        widget.allowed_tools = None if tools is None else sorted(set(tools))
    if "enabled" in payload:
        if type(payload["enabled"]) is not bool:
            raise HubError("VALIDATION_FAILED", "enabled must be true or false", 422)
        if payload["enabled"] and not access_configured(widget, connector):
            hint = {"admin": "Configure admin authentication with me_path, role_path and admin_roles first",
                    "public": "Make the API public, or mark the endpoints visitors may read as public, first"}.get(
                widget.audience, "Set up a sign-in: API login, the token the page already has, or admin authentication")
            raise HubError("VALIDATION_FAILED", hint, 422)
        widget.enabled = payload["enabled"]
    widget.updated_at = utcnow()
    record_audit(db, action="embed.settings", actor_ref=f"admin:{admin.id}", result="success",
                 app_key=application.key, environment=application.environment)


def rotate_widget(db: Session, admin: AdminUser, widget: EmbedWidget, application: Application) -> None:
    widget.public_id = _new_public_id()
    widget.updated_at = utcnow()
    record_audit(db, action="embed.rotate", actor_ref=f"admin:{admin.id}", result="success",
                 app_key=application.key, environment=application.environment)


def _link_view(link: EmbedLink, settings: Settings) -> dict:
    return {"id": link.id, "name": _label(link, settings), "role": link.role,
            "created_at": as_utc(link.created_at).isoformat(),
            "last_used_at": as_utc(link.last_used_at).isoformat() if link.last_used_at else None,
            "expires_at": as_utc(link.expires_at).isoformat()}


def link_views(db: Session, widget: EmbedWidget, settings: Settings) -> list[dict]:
    return [_link_view(link, settings) for link in _active_links(db, widget)]


def user_token_for_link(db: Session, application: Application, link_id: str, settings: Settings) -> str:
    """Return an active signed-in user's decrypted app token so an admin can test an endpoint as them."""

    widget = widget_for(db, application)
    link = db.get(EmbedLink, link_id) if isinstance(link_id, str) else None
    if (widget is None or link is None or link.widget_id != widget.id
            or link.revoked_at is not None or as_utc(link.expires_at) <= utcnow()):
        raise HubError("NOT_FOUND", "That signed-in user was not found or has signed out", 404)
    return decrypt_secret(settings.secret_encryption_key, link.token_ciphertext)


def revoke_links(db: Session, admin: AdminUser, widget: EmbedWidget, application: Application,
                 link_id: str | None) -> int:
    query = select(EmbedLink).where(EmbedLink.widget_id == widget.id, EmbedLink.revoked_at.is_(None))
    if link_id:
        query = query.where(EmbedLink.id == link_id)
    count = 0
    for link in db.scalars(query):
        link.revoked_at = utcnow()
        count += 1
    if link_id and not count:
        raise HubError("NOT_FOUND", "That sign-in was not found", 404)
    record_audit(db, action="embed.revoke", actor_ref=f"admin:{admin.id}", result="success",
                 app_key=application.key, environment=application.environment)
    return count


def preview_token(db: Session, admin: AdminUser, widget: EmbedWidget, application: Application, link_id: str,
                  settings: Settings) -> str:
    link = db.get(EmbedLink, link_id)
    if link is None or link.widget_id != widget.id or link.revoked_at or as_utc(link.expires_at) <= utcnow():
        raise HubError("NOT_FOUND", "That sign-in was not found or has ended", 404)
    record_audit(db, action="embed.preview_as_user", actor_ref=f"admin:{admin.id}", result="success",
                 app_key=application.key, environment=application.environment, trace_id=new_trace_id())
    claims = {"link": link.id, "admin": admin.id, "widget": widget.id,
              "exp": int(utcnow().timestamp()) + PREVIEW_SECONDS}
    raw = base64.urlsafe_b64encode(json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()).decode().rstrip("=")
    return f"{PREVIEW_PREFIX}{raw}.{_preview_digest(settings, raw)}"


def _preview_digest(settings: Settings, raw: str) -> str:
    # A key of its own, so a preview token can never pass as any other signed Hub value.
    key = hmac.new(settings.session_signing_key.encode(), b"embed-preview", hashlib.sha256).digest()
    return base64.urlsafe_b64encode(hmac.new(key, raw.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def _preview_claims(settings: Settings, token: str, widget: EmbedWidget) -> dict | None:
    raw, _, digest = token[len(PREVIEW_PREFIX):].partition(".")
    if not raw or not hmac.compare_digest(digest, _preview_digest(settings, raw)):
        return None
    try:
        claims = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    except (ValueError, json.JSONDecodeError):
        return None
    now = int(utcnow().timestamp())
    if not isinstance(claims, dict) or claims.get("widget") != widget.id or type(claims.get("exp")) is not int             or not now < claims["exp"] <= now + PREVIEW_SECONDS:
        return None
    return claims


# ---- the public widget -----------------------------------------------------------------------------

def public_widget(db: Session, public_id: str) -> tuple[EmbedWidget, Application, Connector]:
    """The widget behind a snippet. Unknown, turned-off and archived ones all look the same."""

    missing = HubError("NOT_FOUND", "This chat is not available", 404)
    if not isinstance(public_id, str) or not PUBLIC_ID_RE.match(public_id):
        raise missing
    widget = db.scalar(select(EmbedWidget).where(EmbedWidget.public_id == public_id))
    # The admin row has no snippet: administrators chat in the sign-in embed.
    if widget is None or not widget.enabled or widget.audience == "admin":
        raise missing
    application = db.get(Application, widget.app_id)
    connector = db.scalar(select(Connector).where(Connector.app_id == widget.app_id))
    if application is None or connector is None or connector.status == "archived" \
            or not access_configured(widget, connector):
        raise missing
    return widget, application, connector


def frame_ancestors(widget: EmbedWidget) -> str:
    return " ".join(["'self'", *widget.allowed_origins])


def _label(link: EmbedLink, settings: Settings) -> str | None:
    if not link.label_ciphertext:
        return None
    try:
        return decrypt_secret(settings.secret_encryption_key, link.label_ciphertext)
    except HubError:
        return None


def sign_in_form(connector: Connector, widget: EmbedWidget | None = None) -> list[dict]:
    # No form when users arrive with the token their page already has.
    auth = auth_for(widget, connector) if widget else (connector.custom_spec or {}).get("user_auth") or {}
    if not auth:
        return []
    fields = auth.get("fields") or []
    secret = ("password", "pin", "secret", "passcode")
    return [{"name": name, "label": name.replace("_", " ").capitalize(),
             "type": "password" if any(word in name.lower() for word in secret)
             else "email" if "email" in name.lower() else "text"} for name in fields]


def _clean_name(value) -> str | None:
    return (" ".join(value.split())[:120] or None) if isinstance(value, str) else None


def _user_ref(document, auth: dict) -> str | None:
    """The user's stable id from the app's identity answer (id_path, default "id"), if it gives one."""

    value = _dig(document, auth.get("id_path") or "id")
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    value = str(value).strip()
    return value if 0 < len(value) <= 200 else None


def user_hash(settings: Settings, application_id: str, user_ref: str | None) -> str | None:
    """A keyed hash of the app's user id: stable across sign-ins, and unreadable without the Hub key."""

    if user_ref is None:
        return None
    message = f"embed-user|{application_id}|{user_ref}".encode()
    return hmac.new(settings.secret_encryption_key.encode(), message, hashlib.sha256).hexdigest()


async def _sign_in_form(db: Session, widget: EmbedWidget, application: Application, connector: Connector, form,
                        settings: Settings, *, auth: dict | None = None,
                        actor_ref: str | None = None) -> tuple[EmbedLink, dict]:
    auth = auth_for(widget, connector) if auth is None else auth
    if "login_path" not in auth:
        raise HubError("VALIDATION_FAILED", "This chat opens from a page where you are already signed in", 422)
    if not isinstance(form, dict):
        raise HubError("VALIDATION_FAILED", "Fill in the sign-in form", 422)
    body = {}
    for name in auth["fields"]:
        value = form.get(name)
        if not isinstance(value, str) or not value or len(value) > MAX_FIELD:
            raise HubError("VALIDATION_FAILED", "Fill in every field of the sign-in form", 422)
        body[name] = value
    status, raw, _ = await execute_request(
        method="POST", url=_auth_url(connector, auth, auth["login_path"]), settings=settings,
        headers={"Accept": "application/json"}, json_body=body, timeout_ms=connector.timeout_ms,
        tls_verify=connector.tls_verify, retries=0)
    if status in {400, 401, 403, 404, 422}:
        raise HubError("SIGN_IN_FAILED", f"{application.name} did not accept these sign-in details", 401)
    if status == 429:
        raise HubError("RATE_LIMITED", "Too many sign-in attempts. Wait a moment and try again.", 429)
    if status >= 400:
        raise HubError("UPSTREAM_ERROR", f"{application.name} could not sign you in right now", 502)
    try:
        token = _dig(json.loads(raw.decode("utf-8")), auth["token_path"])
    except (UnicodeDecodeError, json.JSONDecodeError):
        token = None
    if not isinstance(token, str) or not 8 <= len(token) <= 4096:
        raise HubError("SCHEMA_MISMATCH", f"{application.name} signed you in but returned no token where expected", 502)
    detected = await _detect_admin(widget, connector, token, settings)
    if detected is not None:
        name, user_ref = detected
        return _open_session(db, widget, application, token, name, settings, "embed.sign_in", actor_ref=actor_ref,
                             user_ref=user_ref, role="admin")
    name, user_ref = await _identity(connector, token, settings, auth=auth)
    return _open_session(db, widget, application, token, name, settings, "embed.sign_in", actor_ref=actor_ref,
                         user_ref=user_ref)


async def sign_in(db: Session, widget: EmbedWidget, application: Application, connector: Connector, form,
                  settings: Settings) -> dict:
    """Post the visitor's sign-in form to the app and keep the token it returns. The form is never stored."""

    _link, session = await _sign_in_form(db, widget, application, connector, form, settings)
    return session


async def _sign_in_token(db: Session, widget: EmbedWidget, application: Application, connector: Connector, token,
                         settings: Settings, *, auth: dict | None = None, label: str | None = None,
                         actor_ref: str | None = None) -> tuple[EmbedLink, dict]:
    auth = auth_for(widget, connector) if auth is None else auth
    if not isinstance(token, str) or not 8 <= len(token) <= 4096 or not token.isprintable():
        raise HubError("VALIDATION_FAILED", "The sign-in token is not valid", 422)
    fallback_name = _clean_name(label)
    detected = await _detect_admin(widget, connector, token, settings)
    if detected is not None:
        name, user_ref = detected
        return _open_session(db, widget, application, token, name or fallback_name, settings, "embed.admin_sign_in",
                             actor_ref=actor_ref, user_ref=user_ref, role="admin")
    if "me_path" not in auth:
        # Nothing to ask the app: a wrong token simply fails when the chat reads, and the widget asks for a new one.
        return _open_session(db, widget, application, token, fallback_name, settings, "embed.sign_in_host",
                             actor_ref=actor_ref)
    status, raw, _ = await execute_request(
        method="GET", url=_auth_url(connector, auth, auth["me_path"]), settings=settings,
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        timeout_ms=connector.timeout_ms, tls_verify=connector.tls_verify, retries=0)
    if status in {401, 403, 404}:
        raise HubError("SIGN_IN_FAILED", f"{application.name} did not accept this sign-in", 401)
    if status == 429:
        raise HubError("RATE_LIMITED", "Too many sign-in attempts. Wait a moment and try again.", 429)
    if status >= 400:
        raise HubError("UPSTREAM_ERROR", f"{application.name} could not sign you in right now", 502)
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        document = None
    name = _clean_name(_dig(document, auth["name_path"])) or fallback_name
    return _open_session(db, widget, application, token, name, settings, "embed.sign_in_host", actor_ref=actor_ref,
                         user_ref=_user_ref(document, auth))


async def sign_in_with_token(db: Session, widget: EmbedWidget, application: Application, connector: Connector, token,
                             settings: Settings) -> dict:
    """The page the widget sits on is already signed in to the app: it hands over the user's own token. When the
    app has a me_path the Hub asks it whose token this is before using it; either way the token can only ever read
    that user's data, because the app decides what it may read."""

    _link, session = await _sign_in_token(db, widget, application, connector, token, settings)
    return session


async def admin_sign_in_user(db: Session, admin: AdminUser, application: Application, connector: Connector,
                             payload, settings: Settings) -> dict:
    """Let an admin sign in a user (or paste a user token) right from the Endpoints editor to test endpoints as them."""

    from app.connectors.custom_api import user_auth as parse_user_auth

    if connector.connector_type != "custom_api":
        raise HubError("CONFLICT", "Only a custom API connection can sign in a test user", 409)
    if connector.status == "archived":
        raise HubError("CONFLICT", "Archived apps cannot sign in users", 409)
    if not isinstance(payload, dict):
        raise HubError("VALIDATION_FAILED", "Request body must be an object", 422)
    raw_auth = payload.get("user_auth")
    auth = parse_user_auth(raw_auth) if raw_auth is not None else (connector.custom_spec or {}).get("user_auth")
    widget = ensure_widget(db, application)
    mode = payload.get("mode") or ("form" if auth and "login_path" in auth else "token")
    if mode == "form":
        if not auth or "login_path" not in auth:
            raise HubError("VALIDATION_FAILED", "Set a login path first, or sign in with a user token", 422)
        link, _ = await _sign_in_form(db, widget, application, connector, payload.get("fields"), settings,
                                      auth=auth, actor_ref=f"admin:{admin.id}")
    elif mode == "token":
        link, _ = await _sign_in_token(db, widget, application, connector, payload.get("token"), settings,
                                       auth=auth or {"host_token": True}, label=payload.get("label"),
                                       actor_ref=f"admin:{admin.id}")
    else:
        raise HubError("VALIDATION_FAILED", "Sign-in mode must be form or token", 422)
    return _link_view(link, settings)


async def _detect_admin(widget: EmbedWidget, connector: Connector, token: str,
                        settings: Settings) -> tuple[str | None, str | None] | None:
    """One sign-in for everyone: when the app reports an administrator role for this token, the user is an admin
    in the chat; otherwise a customer. Apps that sign in administrators only refuse everyone else."""

    if widget.audience != "customer" or not admin_identity_configured(connector):
        return None
    customers = bool((connector.custom_spec or {}).get("user_auth"))
    try:
        return await admin_identity(connector, token, settings)
    except HubError as error:
        if customers and error.code in {"PERMISSION_DENIED", "SIGN_IN_FAILED", "UPSTREAM_ERROR", "SCHEMA_MISMATCH"}:
            return None
        raise


def stored_profile(db: Session, widget: EmbedWidget, application: Application, connector: Connector,
                   link: EmbedLink) -> EmbedWidget:
    """The settings a signed-in user chats with: the admin settings for administrators (when they are turned on),
    the sign-in embed's own for everyone else."""

    if widget.audience != "customer" or link.role != "admin" or not admin_identity_configured(connector):
        return widget
    admin = widget_for(db, application, "admin")
    return admin if admin is not None and admin.enabled else widget


async def profile_for(db: Session, widget: EmbedWidget, application: Application, connector: Connector,
                      signed: SignedIn, settings: Settings) -> EmbedWidget:
    """stored_profile, with the administrator role checked again with the app on every turn. Someone who lost the
    role chats as a customer when the app has customers, and is refused when it has only administrators."""

    profile = stored_profile(db, widget, application, connector, signed.link)
    if profile is widget:
        return widget
    try:
        await admin_identity(connector, signed.token, settings)
    except HubError as error:
        if error.code == "PERMISSION_DENIED" and (connector.custom_spec or {}).get("user_auth"):
            return widget
        raise
    return profile


def _open_session(db: Session, widget: EmbedWidget, application: Application, token: str, name: str | None,
                  settings: Settings, action: str, *, actor_ref: str | None = None,
                  user_ref: str | None = None, role: str = "customer") -> tuple[EmbedLink, dict]:
    session = SESSION_PREFIX + secrets.token_urlsafe(32)
    now = utcnow()
    link = EmbedLink(id=new_id(), widget_id=widget.id, session_hash=_hash(session),
                     token_ciphertext=encrypt_secret(settings.secret_encryption_key, token),
                     label_ciphertext=encrypt_secret(settings.secret_encryption_key, name) if name else None,
                     created_at=now, expires_at=now + timedelta(days=widget.session_days),
                     user_hash=user_hash(settings, application.id, user_ref), role=role)
    db.add(link)
    record_audit(db, action=action, actor_ref=actor_ref or f"embed:{link.id}", result="success",
                 app_key=application.key, environment=application.environment)
    return link, {"session": session, "name": name}


async def _identity(connector: Connector, token: str, settings: Settings, *,
                    auth: dict | None = None) -> tuple[str | None, str | None]:
    """The signed-in user's display name and stable id, from me_path when the app has one."""

    auth = connector.custom_spec["user_auth"] if auth is None else auth
    if "me_path" not in auth:
        return None, None
    try:
        status, raw, _ = await execute_request(
            method="GET", url=_auth_url(connector, auth, auth["me_path"]), settings=settings,
            headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
            timeout_ms=connector.timeout_ms, tls_verify=connector.tls_verify, retries=0)
        document = json.loads(raw.decode("utf-8")) if status < 400 else None
    except (HubError, UnicodeDecodeError, json.JSONDecodeError):
        return None, None
    return _clean_name(_dig(document, auth["name_path"])), _user_ref(document, auth)


def resolve_session(db: Session, widget: EmbedWidget, token: str | None, settings: Settings) -> SignedIn | None:
    """The signed-in user behind a widget's session id, or an admin's preview of one."""

    if not isinstance(token, str) or len(token) > 2048:
        return None
    admin_id = None
    if token.startswith(PREVIEW_PREFIX):
        claims = _preview_claims(settings, token, widget)
        if claims is None:
            return None
        link = db.get(EmbedLink, str(claims.get("link") or ""))
        admin_id = str(claims.get("admin") or "") or None
        admin = db.get(AdminUser, admin_id) if admin_id else None
        if admin is None or not admin.is_active:
            return None
    elif token.startswith(SESSION_PREFIX):
        link = db.scalar(select(EmbedLink).where(EmbedLink.session_hash == _hash(token)))
    else:
        return None
    if link is None or link.widget_id != widget.id or link.revoked_at or as_utc(link.expires_at) <= utcnow():
        return None
    if admin_id is None and (link.last_used_at is None or utcnow() - as_utc(link.last_used_at) > timedelta(minutes=1)):
        link.last_used_at = utcnow()
    try:
        user_token = decrypt_secret(settings.secret_encryption_key, link.token_ciphertext)
    except HubError:
        return None
    return SignedIn(link, user_token, _label(link, settings), admin_id)


def end_link(db: Session, link_id: str) -> None:
    """The app refused this user's token while chatting: the session ends, and the page signs in again."""

    link = db.get(EmbedLink, link_id)
    if link is not None and link.revoked_at is None:
        link.revoked_at = utcnow()


def sign_out(db: Session, widget: EmbedWidget, application: Application, token: str | None, settings: Settings) -> None:
    if isinstance(token, str) and token.startswith(SESSION_PREFIX):
        link = db.scalar(select(EmbedLink).where(EmbedLink.session_hash == _hash(token)))
        if link is not None and link.widget_id == widget.id and link.revoked_at is None:
            link.revoked_at = utcnow()
            record_audit(db, action="embed.sign_out", actor_ref=f"embed:{link.id}", result="success",
                         app_key=application.key, environment=application.environment)


def caller_for(application: Application, connector: Connector, session: SignedIn,
               widget: EmbedWidget | None = None) -> EmbedCaller:
    # widget is the profile the user chats with (see profile_for). Read-only, except verified administrators whose
    # admin settings allow confirmed actions. The profile may narrow the tools further; the same list also hides
    # the rest from the model.
    can_write = bool(widget and widget.audience == "admin" and widget.allow_actions and session.admin_id is None)
    identity = ServiceIdentity(id="embed", name="Embedded chat", token_hash="", app_id=application.id,
                               scopes=[READ_SCOPE, WRITE_SCOPE] if can_write else [READ_SCOPE],
                               allowed_tools=widget.allowed_tools if widget else None)
    memory_subject = (memory_subject_for(get_settings(), application.id, session.link.user_hash)
                      if session.link.user_hash and session.admin_id is None else None)
    return EmbedCaller(identity, application, connector, audience=widget.audience if widget else "customer",
                       allowed_skills=widget.allowed_skills if widget else None, memory_subject=memory_subject,
                       link_id=session.link.id, admin_id=session.admin_id)


def memory_subject_for(settings: Settings, application_id: str, user_hash_value: str) -> str:
    """The memory owner for an embedded chat user: their stable hash, keyed again for the memory store."""

    message = f"{application_id}|embed|{user_hash_value}".encode()
    return hmac.new(f"memory:{settings.secret_encryption_key}".encode(), message, hashlib.sha256).hexdigest()


async def verify_admin(connector: Connector, token: str, settings: Settings) -> str | None:
    """Only the application's own authenticated identity response grants an admin role."""

    name, _user_ref_value = await admin_identity(connector, token, settings)
    return name


async def admin_identity(connector: Connector, token: str, settings: Settings) -> tuple[str | None, str | None]:
    """The verified administrator's name and stable id. Refuses anyone without an admin role."""
    auth = (connector.custom_spec or {}).get("admin_auth") or {}
    if not admin_identity_configured(connector):
        raise HubError("PERMISSION_DENIED", "Admin identity verification is not configured", 403)
    status, raw, _ = await execute_request(
        method="GET", url=_auth_url(connector, auth, auth["me_path"]), settings=settings,
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        timeout_ms=connector.timeout_ms, tls_verify=connector.tls_verify, retries=0)
    if status in {401, 403, 404}:
        raise HubError("SIGN_IN_FAILED", "The application did not accept this administrator", 401)
    if status >= 400:
        raise HubError("UPSTREAM_ERROR", "Administrator identity could not be verified", 502)
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HubError("SCHEMA_MISMATCH", "The application returned an invalid identity response", 502) from None
    role = _dig(document, auth["role_path"])
    roles = [role] if isinstance(role, str) else role if isinstance(role, list) else []
    if not any(isinstance(item, str) and item in auth["admin_roles"] for item in roles):
        raise HubError("PERMISSION_DENIED", "This assistant requires an owner or administrator account", 403)
    return _clean_name(_dig(document, auth.get("name_path", "name"))), _user_ref(document, auth)
