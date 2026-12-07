"""Files the chat assistant makes (PDF reports), downloadable until they expire.

Revision ID: a9c1e3f5b702
Revises: f8a2b4c6d901
"""
from alembic import op
import sqlalchemy as sa

revision = "a9c1e3f5b702"
down_revision = "f8a2b4c6d901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chat_files",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("app_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("filename", sa.String(120), nullable=False),
        sa.Column("media_type", sa.String(64), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("trace_id", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chat_files_app_id", "chat_files", ["app_id"])


def downgrade():
    op.drop_index("ix_chat_files_app_id", table_name="chat_files")
    op.drop_table("chat_files")
