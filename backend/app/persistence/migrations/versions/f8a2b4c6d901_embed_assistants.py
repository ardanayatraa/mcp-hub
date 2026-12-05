"""Customer/admin widgets and session-bound pending actions.

Revision ID: f8a2b4c6d901
Revises: d7f9a1c3e528
"""
from alembic import op
import sqlalchemy as sa

revision = "f8a2b4c6d901"
down_revision = "d7f9a1c3e528"
branch_labels = None
depends_on = None


def upgrade():
    # SQLite cannot drop its unnamed app_id UNIQUE constraint in place. Preserve
    # referencing links while rebuilding; the migration connection owns this pragma.
    sqlite = op.get_bind().dialect.name == "sqlite"
    foreign_keys = op.get_bind().exec_driver_sql("PRAGMA foreign_keys").scalar() if sqlite else None
    if sqlite:
        with op.get_context().autocommit_block():
            op.execute("PRAGMA foreign_keys=OFF")
    naming = {"uq": "uq_%(table_name)s_%(column_0_name)s"}
    with op.batch_alter_table("embed_widgets", naming_convention=naming) as batch:
        if sqlite:
            batch.drop_constraint("uq_embed_widgets_app_id", type_="unique")
        else:
            constraints = sa.inspect(op.get_bind()).get_unique_constraints("embed_widgets")
            for constraint in constraints:
                if constraint["column_names"] == ["app_id"]:
                    batch.drop_constraint(constraint["name"], type_="unique")
        batch.add_column(sa.Column("audience", sa.String(16), nullable=False, server_default="customer"))
        batch.add_column(sa.Column("instructions", sa.Text(), nullable=False, server_default=""))
        batch.add_column(sa.Column("allowed_skills", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("allow_actions", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_unique_constraint("uq_embed_app_audience", ["app_id", "audience"])
    if sqlite:
        with op.get_context().autocommit_block():
            op.execute(f"PRAGMA foreign_keys={'ON' if foreign_keys else 'OFF'}")
        if op.get_bind().exec_driver_sql("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("Foreign key check failed after Embed migration")
    op.create_table(
        "embed_actions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("widget_id", sa.String(36), sa.ForeignKey("embed_widgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("link_id", sa.String(36), sa.ForeignKey("embed_links.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tool_name", sa.String(80), nullable=False),
        sa.Column("tool_hash", sa.String(64), nullable=False),
        sa.Column("widget_hash", sa.String(64), nullable=False),
        sa.Column("arguments_ciphertext", sa.Text(), nullable=False),
        sa.Column("trace_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    # Downgrade discards the new admin widgets; original customer IDs stay intact.
    op.drop_table("embed_actions")
    op.execute("DELETE FROM embed_links WHERE widget_id IN (SELECT id FROM embed_widgets WHERE audience = 'admin')")
    op.execute("DELETE FROM embed_widgets WHERE audience = 'admin'")
    sqlite = op.get_bind().dialect.name == "sqlite"
    foreign_keys = op.get_bind().exec_driver_sql("PRAGMA foreign_keys").scalar() if sqlite else None
    if sqlite:
        with op.get_context().autocommit_block():
            op.execute("PRAGMA foreign_keys=OFF")
    with op.batch_alter_table("embed_widgets") as batch:
        batch.drop_constraint("uq_embed_app_audience", type_="unique")
        for name in ("audience", "instructions", "allowed_skills", "allow_actions"):
            batch.drop_column(name)
        batch.create_unique_constraint("uq_embed_widgets_app_id", ["app_id"])
    if sqlite:
        with op.get_context().autocommit_block():
            op.execute(f"PRAGMA foreign_keys={'ON' if foreign_keys else 'OFF'}")
