"""Protocol selection for custom chat providers.

Revision ID: d7f9a1c3e528
Revises: c6e8a0b2d417
"""

from alembic import op
import sqlalchemy as sa

revision = "d7f9a1c3e528"
down_revision = "c6e8a0b2d417"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("model_providers", sa.Column("protocol", sa.String(16), nullable=False, server_default="openai"))
    op.execute("UPDATE model_providers SET protocol = 'anthropic' WHERE key = 'anthropic'")


def downgrade():
    # Older releases speak only Chat Completions for custom providers.
    op.execute("UPDATE model_providers SET enabled = false WHERE protocol = 'anthropic' AND key <> 'anthropic'")
    op.drop_column("model_providers", "protocol")
