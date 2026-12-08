"""Chat files hold more kinds of file (Word, Excel, PowerPoint from the code sandbox): a longer media type.

Revision ID: f9b1d3e5a7c8
Revises: e8a0c2d4f246
"""
import sqlalchemy as sa
from alembic import op

revision = "f9b1d3e5a7c8"
down_revision = "e8a0c2d4f246"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("chat_files") as batch:
        batch.alter_column("media_type", existing_type=sa.String(64), type_=sa.String(128), existing_nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("chat_files") as batch:
        batch.alter_column("media_type", existing_type=sa.String(128), type_=sa.String(64), existing_nullable=False)
