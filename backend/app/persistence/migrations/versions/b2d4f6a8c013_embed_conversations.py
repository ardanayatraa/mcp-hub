"""Saved conversations for signed-in widget users, and a stable user hash on widget sessions.

Revision ID: b2d4f6a8c013
Revises: a9c1e3f5b702
"""
from alembic import op
import sqlalchemy as sa

revision = "b2d4f6a8c013"
down_revision = "a9c1e3f5b702"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("embed_links") as batch:
        batch.add_column(sa.Column("user_hash", sa.String(64), nullable=True))
        batch.create_index("ix_embed_links_user_hash", ["user_hash"])
    op.create_table(
        "embed_conversations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("widget_id", sa.String(36), sa.ForeignKey("embed_widgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_hash", sa.String(64), nullable=False),
        sa.Column("title_ciphertext", sa.Text(), nullable=False),
        sa.Column("messages_ciphertext", sa.Text(), nullable=False),
        sa.Column("message_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_embed_conversation_owner", "embed_conversations", ["widget_id", "owner_hash", "updated_at"])


def downgrade():
    op.drop_index("ix_embed_conversation_owner", table_name="embed_conversations")
    op.drop_table("embed_conversations")
    with op.batch_alter_table("embed_links") as batch:
        batch.drop_index("ix_embed_links_user_hash")
        batch.drop_column("user_hash")
