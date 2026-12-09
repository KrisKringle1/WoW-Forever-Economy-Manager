"""add trades table for portfolio & trade ledger

Revision ID: 0003_trade_ledger
Revises: 0002_etl_runs
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_trade_ledger"
down_revision: str | Sequence[str] | None = "0002_etl_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    if "trades" not in existing:
        op.create_table(
            "trades",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("house_id", sa.Integer(), nullable=False),
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("item_name", sa.String(length=255), nullable=False),
            sa.Column("side", sa.String(length=8), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("unit_price_copper", sa.Integer(), nullable=False),
            sa.Column("ah_cut_copper", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("source", sa.String(length=16), nullable=False, server_default="manual"),
            sa.Column("external_id", sa.String(length=128), nullable=True),
            sa.Column("notes", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("executed_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("house_id", "external_id", name="uq_trade_house_external_id"),
        )
        op.create_index("ix_trades_house_id", "trades", ["house_id"])
        op.create_index("ix_trades_item_id", "trades", ["item_id"])
        op.create_index("ix_trades_side", "trades", ["side"])
        op.create_index("ix_trades_external_id", "trades", ["external_id"])
        op.create_index("ix_trades_executed_at", "trades", ["executed_at"])
        op.create_index("ix_trades_house_item_exec", "trades", ["house_id", "item_id", "executed_at"])
        if "_alembic_owned_tables" in existing:
            bind.execute(
                sa.text(
                    "INSERT INTO _alembic_owned_tables (revision, table_name) VALUES (:rev, :tbl)"
                ),
                {"rev": revision, "tbl": "trades"},
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "_alembic_owned_tables" not in inspector.get_table_names():
        return
    owned = bind.execute(
        sa.text(
            "SELECT 1 FROM _alembic_owned_tables WHERE revision = :rev AND table_name = 'trades'"
        ),
        {"rev": revision},
    ).fetchone()
    if owned and "trades" in inspector.get_table_names():
        op.drop_table("trades")
        bind.execute(
            sa.text("DELETE FROM _alembic_owned_tables WHERE revision = :rev"),
            {"rev": revision},
        )
