"""Session-bound approval of a fixed write request; no upstream write occurs at preparation."""

import hashlib
import json
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.connectors import user_credential
from app.errors import HubError
from app.ids import as_utc, new_id, new_trace_id, utcnow
from app.persistence.models import EmbedAction, EmbedWidget, RestToolMapping, ToolDefinition
from app.privacy.pii_inspector import tree_contains_pii
from app.security.audit import record_audit
from app.security.authorization import reject_forbidden_keys
from app.security.crypto import decrypt_secret, encrypt_secret
from app.services import embed
from app.tools import catalog, dispatch
from app.tools.definitions import WRITE_TEMPLATES
from app.tools.rest_mapper import render_path
from app.tools.schema_tools import validate_arguments


def widget_hash(widget: EmbedWidget) -> str:
    data = [widget.public_id, widget.enabled, widget.audience, widget.allow_actions,
            widget.allowed_tools, widget.allowed_skills, widget.instructions, widget.allowed_origins]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _tool(db, caller, name):
    if not caller.can_write or name not in {tool.name for tool in catalog.visible_tools(db, caller)}:
        raise HubError("PERMISSION_DENIED", "This action is not available to this assistant", 403)
    tool = db.scalar(select(ToolDefinition).where(ToolDefinition.mcp_name == name,
                                                 ToolDefinition.connector_id == caller.connector.id,
                                                 ToolDefinition.status == "published"))
    if tool is None or tool.template not in WRITE_TEMPLATES:
        raise HubError("PERMISSION_DENIED", "Only published action tools can be confirmed", 403)
    return tool


def prepare(db: Session, widget: EmbedWidget, profile: EmbedWidget, signed: embed.SignedIn, caller, name: str,
            arguments: dict, settings: Settings) -> dict:
    """widget is the sign-in embed the user chats in; profile the verified admin settings they chat with."""

    if profile.audience != "admin" or not profile.allow_actions or signed.admin_id is not None:
        raise HubError("PERMISSION_DENIED", "Actions require an authenticated admin assistant", 403)
    if tree_contains_pii(arguments):
        raise HubError("PII_DETECTED", "Input blocked by privacy policy", 422)
    reject_forbidden_keys(arguments)
    tool = _tool(db, caller, name)
    validate_arguments(tool.input_schema, arguments)
    mapping = db.get(RestToolMapping, tool.mapping_id)
    if mapping is None:
        raise HubError("CONFLICT", "The action mapping is no longer available", 409)
    # Path values say which record changes; the rest is what the user is asked to approve.
    _path, changes = render_path(mapping.path_template, arguments)
    target = {key: value for key, value in arguments.items() if key not in changes}
    now = utcnow()
    action = EmbedAction(id=new_id(), widget_id=widget.id, link_id=signed.link.id,
                         tool_name=name, tool_hash=tool.content_hash, widget_hash=widget_hash(profile),
                         arguments_ciphertext=encrypt_secret(settings.secret_encryption_key, json.dumps(arguments)),
                         trace_id=new_trace_id(), status="pending", created_at=now, expires_at=now + timedelta(minutes=10))
    db.add(action)
    record_audit(db, action="embed.action.prepare", actor_ref=caller.actor_ref, app_key=caller.application.key,
                 environment=caller.application.environment, tool_key=tool.tool_key, trace_id=action.trace_id, result="success")
    db.commit()
    # The card shows the change in plain words: never the request line or raw body.
    return {"id": action.id, "title": catalog.tool_title(tool), "operation": tool.template,
            "target": target, "changes": changes, "status": "pending", "expires_at": action.expires_at.isoformat()}


async def decide(db: Session, widget: EmbedWidget, profile: EmbedWidget, application, connector,
                 signed: embed.SignedIn, action_id: str, decision: str, settings: Settings) -> dict:
    if not isinstance(decision, str) or decision not in {"confirm", "cancel"}:
        raise HubError("VALIDATION_FAILED", "Decision must be confirm or cancel", 422)
    action = db.get(EmbedAction, action_id)
    if action is None or action.widget_id != widget.id or action.link_id != signed.link.id or signed.admin_id:
        raise HubError("NOT_FOUND", "Action is not available in this session", 404)
    if action.status != "pending" or as_utc(action.expires_at) <= utcnow():
        raise HubError("CONFLICT", "This action is already handled or expired", 409)
    caller = embed.caller_for(application, connector, signed, profile)
    if decision == "confirm":
        if profile.audience != "admin":
            raise HubError("PERMISSION_DENIED", "Actions require an authenticated admin assistant", 403)
        await embed.verify_admin(connector, signed.token, settings)
        tool = _tool(db, caller, action.tool_name)
        if widget_hash(profile) != action.widget_hash or tool.content_hash != action.tool_hash:
            raise HubError("CONFLICT", "Assistant or action settings changed; request a new action", 409)
    # The compare-and-set is committed before any remote side effect. Even if a
    # process crashes or a response is lost, this action can never be submitted twice.
    state = "cancelled" if decision == "cancel" else "executing"
    changed = db.execute(update(EmbedAction).where(EmbedAction.id == action.id,
                                                  EmbedAction.status == "pending",
                                                  EmbedAction.expires_at > utcnow()).values(status=state)
                         .execution_options(synchronize_session=False))
    if changed.rowcount != 1:
        db.rollback()
        raise HubError("CONFLICT", "This action is already handled or expired", 409)
    record_audit(db, action=f"embed.action.{decision}", actor_ref=caller.actor_ref, app_key=application.key,
                 environment=application.environment, tool_key=action.tool_name, trace_id=action.trace_id, result="success")
    db.commit()
    if decision == "cancel":
        return {"id": action.id, "status": state}
    arguments = json.loads(decrypt_secret(settings.secret_encryption_key, action.arguments_ciphertext))
    handle = user_credential.push(signed.token)
    try:
        outcome = await dispatch.execute(db, action.tool_name, arguments, caller_for=lambda _db: caller,
                                         delegation=None, trace=action.trace_id)
    finally:
        user_credential.reset(handle)
    action.status = "failed" if outcome.error else "completed"
    if outcome.error and outcome.error.code == "UPSTREAM_UNAUTHORIZED":
        embed.end_link(db, signed.link.id)
    db.commit()
    if outcome.error:
        raise outcome.error
    return {"id": action.id, "status": action.status, "result": outcome.payload}
