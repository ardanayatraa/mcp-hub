"""Saved conversations of signed-in embedded chat users, so they can pick one up again later.

A conversation belongs to the person, not to one sign-in: it is keyed by the user hash the app's identity
endpoint gave (see embed.user_hash), so it follows them after they sign out and back in. When the app does
not say who the user is, it is kept for that one widget session only. Messages are stored encrypted, the
newest MAX_MESSAGES of each conversation and the newest MAX_CONVERSATIONS per person, and expire after
RETENTION of inactivity. Administrators cannot read them: no admin endpoint returns their content.
"""

import hashlib
import hmac
import json
import re
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import HubError
from app.ids import as_utc, new_id, utcnow
from app.persistence.models import EmbedConversation, EmbedLink, EmbedWidget
from app.privacy.pii_inspector import tree_contains_pii
from app.security.crypto import decrypt_secret, encrypt_secret

RETENTION = timedelta(days=30)
MAX_CONVERSATIONS = 20
MAX_MESSAGES = 60
MAX_TEXT = 8000
TITLE_CHARS = 60
MAX_FILES = 5
# A report the assistant made: its card comes back with the conversation (the link itself expires after a day).
FILE_URL = re.compile(r"^(?:https?://[^\s/]+)?/api/files/v1/[A-Za-z0-9_-]{40,64}$")


def owner_for(settings: Settings, link: EmbedLink) -> str:
    """Whose conversations these are: the person behind the session, or the session itself."""

    if link.user_hash:
        return link.user_hash
    return hmac.new(settings.secret_encryption_key.encode(), f"embed-link|{link.id}".encode(),
                    hashlib.sha256).hexdigest()


def _read(settings: Settings, ciphertext: str):
    try:
        return json.loads(decrypt_secret(settings.secret_encryption_key, ciphertext))
    except (HubError, ValueError):
        return None


def _seal(settings: Settings, value) -> str:
    return encrypt_secret(settings.secret_encryption_key, json.dumps(value, ensure_ascii=False))


def _live(db: Session, widget: EmbedWidget, owner: str):
    return (select(EmbedConversation)
            .where(EmbedConversation.widget_id == widget.id, EmbedConversation.owner_hash == owner,
                   EmbedConversation.expires_at > utcnow()))


def listing(db: Session, settings: Settings, widget: EmbedWidget, owner: str) -> list[dict]:
    rows = db.scalars(_live(db, widget, owner).order_by(EmbedConversation.updated_at.desc())
                      .limit(MAX_CONVERSATIONS))
    return [{"id": row.id, "title": _read(settings, row.title_ciphertext) or "…", "messages": row.message_count,
             "updated_at": as_utc(row.updated_at).isoformat()} for row in rows]


def find(db: Session, widget: EmbedWidget, owner: str, conversation_id) -> EmbedConversation:
    row = None
    if isinstance(conversation_id, str) and 0 < len(conversation_id) <= 36:
        row = db.scalar(_live(db, widget, owner).where(EmbedConversation.id == conversation_id))
    if row is None:
        raise HubError("NOT_FOUND", "This conversation is no longer available", 404)
    return row


def _files(files) -> list[dict]:
    """The report cards worth keeping with an answer: name, link, size and when the link stops working."""

    kept = []
    for item in files if isinstance(files, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("url"), str) or not FILE_URL.match(item["url"]):
            continue
        size = item.get("size")
        kept.append({"name": str(item.get("name") or "report.pdf")[:200], "url": item["url"],
                     "size": size if isinstance(size, int) and not isinstance(size, bool) and size >= 0 else 0,
                     "expires_at": str(item.get("expires_at") or "")[:40]})
    return kept[:MAX_FILES]


def messages(settings: Settings, row: EmbedConversation) -> list[dict]:
    stored = _read(settings, row.messages_ciphertext)
    if not isinstance(stored, list):
        return []
    shown = []
    for item in stored:
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant") or not isinstance(item.get("text"), str):
            continue
        message = {"role": item["role"], "text": item["text"]}
        files = _files(item.get("files")) if item["role"] == "assistant" else []
        if files:
            message["files"] = files
        shown.append(message)
    return shown


def view(settings: Settings, row: EmbedConversation) -> dict:
    return {"id": row.id, "title": _read(settings, row.title_ciphertext) or "…", "messages": messages(settings, row),
            "updated_at": as_utc(row.updated_at).isoformat()}


def remove(db: Session, widget: EmbedWidget, owner: str, conversation_id) -> None:
    db.delete(find(db, widget, owner, conversation_id))


def remember(db: Session, settings: Settings, widget: EmbedWidget, owner: str, conversation_id: str | None,
             user_text: str, answer: str, files=None) -> str:
    """Add one exchange to a conversation (a new one when conversation_id is None) and return its id.

    files are the reports the answer made, so their cards come back when the conversation is opened again.
    An empty user_text adds only the answer: a turn the app started itself (checking a confirmed change).
    """

    now = utcnow()
    added = [{"role": "user", "text": user_text[:MAX_TEXT]}] if user_text.strip() else []
    made = _files(files)
    if answer.strip() or made:
        reply = {"role": "assistant", "text": answer.strip()[:MAX_TEXT]}
        if made:
            reply["files"] = made
        added.append(reply)
    # Older history with personal data is never replayed to the model; it is not kept either. An answer that made
    # files keeps their cards without its text, so the conversation still shows what was handed over.
    for item in added:
        if item.get("files") and tree_contains_pii(item["text"]):
            item["text"] = ""
    added = [item for item in added if item.get("files") or not tree_contains_pii(item["text"])]
    if conversation_id is None:
        title = " ".join((user_text or answer).split())[:TITLE_CHARS] or "…"
        row = EmbedConversation(id=new_id(), widget_id=widget.id, owner_hash=owner,
                                title_ciphertext=_seal(settings, "…" if tree_contains_pii(title) else title),
                                messages_ciphertext=_seal(settings, []), message_count=0, created_at=now)
        db.add(row)
        stored: list[dict] = []
    else:
        row = find(db, widget, owner, conversation_id)
        stored = messages(settings, row)
    stored = (stored + added)[-MAX_MESSAGES:]
    row.messages_ciphertext = _seal(settings, stored)
    row.message_count = len(stored)
    row.updated_at = now
    row.expires_at = now + RETENTION
    db.flush()
    # The newest conversations stay; the oldest make room.
    keep = select(EmbedConversation.id).where(EmbedConversation.widget_id == widget.id,
                                               EmbedConversation.owner_hash == owner) \
        .order_by(EmbedConversation.updated_at.desc()).limit(MAX_CONVERSATIONS)
    db.execute(delete(EmbedConversation).where(EmbedConversation.widget_id == widget.id,
                                               EmbedConversation.owner_hash == owner,
                                               EmbedConversation.id.not_in(keep)))
    return row.id


def purge_expired(db: Session) -> int:
    return db.execute(delete(EmbedConversation).where(EmbedConversation.expires_at < utcnow())).rowcount or 0
