"""Chat code sandbox switch: administrators' chats may run Python in the sandbox when a super admin allows it.

Revision ID: d6f8b0c2e135
Revises: c5e7a9b1d024
"""
import sqlalchemy as sa
from alembic import op

revision = "d6f8b0c2e135"
down_revision = "c5e7a9b1d024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("chat_settings") as batch:
        batch.add_column(sa.Column("code_execution", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("chat_settings") as batch:
        batch.drop_column("code_execution")
