"""add etl_runs table

Revision ID: 0002_etl_runs
Revises: 0001_initial_schema
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_etl_runs"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "etl_runs" not in inspector.get_table_names():
        op.create_table(
            "etl_runs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("run_type", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("started_at", sa.DateTime(), nullable=False),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
            sa.Column("items_synced", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("snapshots_written", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("alerts_sent", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.String(length=500), nullable=True),
        )
        op.create_index("ix_etl_runs_run_type", "etl_runs", ["run_type"])
        op.create_index("ix_etl_runs_status", "etl_runs", ["status"])


def downgrade() -> None:
    op.drop_table("etl_runs")
