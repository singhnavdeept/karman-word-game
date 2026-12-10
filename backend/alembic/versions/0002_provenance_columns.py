"""Add model and config provenance columns to step scores and climb results."""

import sqlalchemy as sa

from alembic import op

revision = "0002_provenance_columns"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _add_column_if_missing(table_name: str, column: sa.Column) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns(table_name)}
    if column.name not in existing:
        op.add_column(table_name, column)


def upgrade() -> None:
    for table in ("computed_step_scores", "climb_results"):
        _add_column_if_missing(
            table,
            sa.Column("embedding_model", sa.String(120), nullable=False, server_default=""),
        )
        _add_column_if_missing(
            table,
            sa.Column("rarity_model", sa.String(120), nullable=False, server_default=""),
        )
        _add_column_if_missing(
            table,
            sa.Column("config_hash", sa.String(32), nullable=False, server_default=""),
        )


def downgrade() -> None:
    for table in ("climb_results", "computed_step_scores"):
        op.drop_column(table, "config_hash")
        op.drop_column(table, "rarity_model")
        op.drop_column(table, "embedding_model")
