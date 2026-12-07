"""Two embeds per app: public and sign-in. Admins get their settings inside the sign-in embed.

A customer widget of a public API becomes the public embed. An admin widget becomes the admin settings of
the sign-in embed; when the app has no sign-in embed yet, the admin widget's snippet becomes that embed (so
it keeps working) and its settings move to a new admin row. Sessions remember the signed-in user's role.

Revision ID: c5e7a9b1d024
Revises: b2d4f6a8c013
"""
import json
import secrets
import uuid

import sqlalchemy as sa
from alembic import op

revision = "c5e7a9b1d024"
down_revision = "b2d4f6a8c013"
branch_labels = None
depends_on = None

widgets = sa.table(
    "embed_widgets", sa.column("id", sa.String), sa.column("app_id", sa.String), sa.column("audience", sa.String),
    sa.column("instructions", sa.Text), sa.column("allowed_skills", sa.JSON(none_as_null=True)),
    sa.column("allow_actions", sa.Boolean),
    sa.column("public_id", sa.String), sa.column("enabled", sa.Boolean), sa.column("allowed_origins", sa.JSON),
    sa.column("title", sa.String), sa.column("accent", sa.String), sa.column("position", sa.String),
    sa.column("session_days", sa.Integer), sa.column("allowed_tools", sa.JSON(none_as_null=True)),
    sa.column("created_at", sa.DateTime(timezone=True)), sa.column("updated_at", sa.DateTime(timezone=True)))
links = sa.table("embed_links", sa.column("widget_id", sa.String), sa.column("role", sa.String))
connectors = sa.table("connectors", sa.column("app_id", sa.String), sa.column("connector_type", sa.String),
                      sa.column("auth_type", sa.String), sa.column("custom_spec", sa.JSON))


def _spec(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _public_api(row) -> bool:
    spec = _spec(row.custom_spec)
    return (row.connector_type == "custom_api" and row.auth_type == "none" and not spec.get("user_auth")
            and spec.get("public_chat") is True)


def upgrade():
    with op.batch_alter_table("embed_links") as batch:
        batch.add_column(sa.Column("role", sa.String(16), nullable=False, server_default="customer"))
    bind = op.get_bind()
    public_apps = {row.app_id for row in bind.execute(sa.select(connectors)) if _public_api(row)}
    rows = list(bind.execute(sa.select(widgets)))
    for row in rows:
        if row.audience == "customer" and row.app_id in public_apps:
            bind.execute(widgets.update().where(widgets.c.id == row.id).values(audience="public"))
    sign_in_apps = {row.app_id for row in rows if row.audience == "customer" and row.app_id not in public_apps}
    for row in rows:
        if row.audience != "admin":
            continue
        bind.execute(links.update().where(links.c.widget_id == row.id).values(role="admin"))
        if row.app_id in sign_in_apps:
            continue
        # No sign-in embed yet: the admin snippet becomes it, and its settings move to a new admin row.
        bind.execute(widgets.update().where(widgets.c.id == row.id).values(
            audience="customer", instructions="", allowed_skills=None, allow_actions=False, allowed_tools=None))
        bind.execute(widgets.insert().values(
            id=str(uuid.uuid4()), app_id=row.app_id, audience="admin", instructions=row.instructions,
            allowed_skills=row.allowed_skills, allow_actions=row.allow_actions,
            public_id="w_" + secrets.token_urlsafe(15).replace("-", "a").replace("_", "b"), enabled=row.enabled,
            allowed_origins=[], title=row.title, accent=row.accent, position=row.position,
            session_days=row.session_days, allowed_tools=row.allowed_tools, created_at=row.created_at,
            updated_at=row.updated_at))


def downgrade():
    # One customer widget per app again: a public embed takes that place only where no sign-in embed exists.
    bind = op.get_bind()
    rows = list(bind.execute(sa.select(widgets.c.id, widgets.c.app_id, widgets.c.audience)))
    signed = {row.app_id for row in rows if row.audience == "customer"}
    for row in rows:
        if row.audience == "public":
            if row.app_id in signed:
                bind.execute(widgets.delete().where(widgets.c.id == row.id))
            else:
                bind.execute(widgets.update().where(widgets.c.id == row.id).values(audience="customer"))
    with op.batch_alter_table("embed_links") as batch:
        batch.drop_column("role")
