"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "items" not in existing:
        op.create_table(
            "items",
            sa.Column("item_id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("quality", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("icon", sa.String(length=128), nullable=False, server_default=""),
            sa.Column("item_class", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("item_subclass", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("item_level", sa.Integer(), nullable=False, server_default="0"),
        )
        op.create_index("ix_items_name", "items", ["name"])

    if "price_snapshots" not in existing:
        op.create_table(
            "price_snapshots",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("house_id", sa.Integer(), nullable=False),
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("ts", sa.Integer(), nullable=False),
            sa.Column("granularity", sa.String(length=8), nullable=False, server_default="1h"),
            sa.Column("min_buyout", sa.Integer(), nullable=False),
            sa.Column("market_value", sa.Integer(), nullable=False),
            sa.Column("median_price", sa.Integer(), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("num_auctions", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sold_per_day", sa.Float(), nullable=True),
            sa.Column("sale_rate", sa.Float(), nullable=True),
            sa.UniqueConstraint(
                "house_id", "item_id", "ts", "granularity", name="uq_snapshot_house_item_ts_gran"
            ),
        )
        op.create_index("ix_price_snapshots_house_id", "price_snapshots", ["house_id"])
        op.create_index("ix_price_snapshots_item_id", "price_snapshots", ["item_id"])
        op.create_index("ix_price_snapshots_ts", "price_snapshots", ["ts"])
        op.create_index("ix_snapshot_lookup", "price_snapshots", ["house_id", "item_id", "ts"])

    if "watchlist_items" not in existing:
        op.create_table(
            "watchlist_items",
            sa.Column("item_id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("category", sa.String(length=64), nullable=False, server_default="flip"),
            sa.Column("z_threshold", sa.Float(), nullable=False, server_default="1.5"),
            sa.Column("discount_pct_threshold", sa.Float(), nullable=False, server_default="20.0"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("notes", sa.String(length=255), nullable=False, server_default=""),
        )

    if "alert_subscriptions" not in existing:
        op.create_table(
            "alert_subscriptions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("discord_user_id", sa.String(length=32), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("item_id", "discord_user_id", name="uq_subscription_item_user"),
        )
        op.create_index("ix_alert_subscriptions_item_id", "alert_subscriptions", ["item_id"])
        op.create_index(
            "ix_alert_subscriptions_discord_user_id",
            "alert_subscriptions",
            ["discord_user_id"],
        )

    if "alert_logs" not in existing:
        op.create_table(
            "alert_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("house_id", sa.Integer(), nullable=False),
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("item_name", sa.String(length=255), nullable=False),
            sa.Column("scan_ts", sa.Integer(), nullable=False),
            sa.Column("min_buyout", sa.Integer(), nullable=False),
            sa.Column("baseline_median", sa.Float(), nullable=False),
            sa.Column("z_score", sa.Float(), nullable=False),
            sa.Column("discount_pct", sa.Float(), nullable=False),
            sa.Column("sent_to_discord", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_alert_logs_house_id", "alert_logs", ["house_id"])
        op.create_index("ix_alert_logs_item_id", "alert_logs", ["item_id"])
        op.create_index("ix_alert_logs_scan_ts", "alert_logs", ["scan_ts"])

    if "recipes" not in existing:
        op.create_table(
            "recipes",
            sa.Column("recipe_id", sa.Integer(), primary_key=True),
            sa.Column("spell_id", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("profession", sa.String(length=64), nullable=False),
            sa.Column("product_item_id", sa.Integer(), nullable=True),
            sa.Column("product_qty", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("reagents", sa.JSON(), nullable=False),
            sa.Column("skill_req", sa.Integer(), nullable=True),
        )
        op.create_index("ix_recipes_name", "recipes", ["name"])
        op.create_index("ix_recipes_profession", "recipes", ["profession"])
        op.create_index("ix_recipes_product_item_id", "recipes", ["product_item_id"])


def downgrade() -> None:
    for table in (
        "recipes",
        "alert_logs",
        "alert_subscriptions",
        "watchlist_items",
        "price_snapshots",
        "items",
    ):
        op.drop_table(table)
