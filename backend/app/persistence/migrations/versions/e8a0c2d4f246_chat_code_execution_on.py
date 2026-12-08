"""Chat code sandbox on by default: every app's administrators' chats may run Python when the Hub has a sandbox.

Revision ID: e8a0c2d4f246
Revises: d6f8b0c2e135
"""
import sqlalchemy as sa
from alembic import op

revision = "e8a0c2d4f246"
down_revision = "d6f8b0c2e135"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("chat_settings") as batch:
        batch.alter_column("code_execution", existing_type=sa.Boolean(), existing_nullable=False,
                           server_default=sa.true())
    op.execute(sa.text("UPDATE chat_settings SET code_execution = :on").bindparams(on=True))


def downgrade() -> None:
    with op.batch_alter_table("chat_settings") as batch:
        batch.alter_column("code_execution", existing_type=sa.Boolean(), existing_nullable=False,
                           server_default=sa.false())
