from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _utcnow() -> datetime:
    """Naive UTC timestamp (matches existing stored values)."""
    return datetime.now(UTC).replace(tzinfo=None)


class Item(Base):
    __tablename__ = "items"

    item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    quality: Mapped[int] = mapped_column(Integer, default=1)
    icon: Mapped[str] = mapped_column(String(128), default="")
    item_class: Mapped[int] = mapped_column(Integer, default=0)
    item_subclass: Mapped[int] = mapped_column(Integer, default=0)
    item_level: Mapped[int] = mapped_column(Integer, default=0)


class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"
    __table_args__ = (
        UniqueConstraint("house_id", "item_id", "ts", "granularity", name="uq_snapshot_house_item_ts_gran"),
        Index("ix_snapshot_lookup", "house_id", "item_id", "ts"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    house_id: Mapped[int] = mapped_column(Integer, index=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    ts: Mapped[int] = mapped_column(Integer, index=True)  # Unix seconds
    granularity: Mapped[str] = mapped_column(String(8), default="1h")  # "1h" or "1d"
    min_buyout: Mapped[int] = mapped_column(Integer)  # Copper per unit
    market_value: Mapped[int] = mapped_column(Integer)  # Copper per unit
    median_price: Mapped[int] = mapped_column(Integer)  # Copper per unit
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    num_auctions: Mapped[int] = mapped_column(Integer, default=0)
    sold_per_day: Mapped[float | None] = mapped_column(Float, nullable=True)
    sale_rate: Mapped[float | None] = mapped_column(Float, nullable=True)


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"

    item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(64), default="flip")  # fishing | rogue | herb | pearl
    z_threshold: Mapped[float] = mapped_column(Float, default=1.5)
    discount_pct_threshold: Mapped[float] = mapped_column(Float, default=20.0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(String(255), default="")


class AlertSubscription(Base):
    """A Discord user subscribed to DM sniper alerts for a watched item."""

    __tablename__ = "alert_subscriptions"
    __table_args__ = (
        UniqueConstraint("item_id", "discord_user_id", name="uq_subscription_item_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    discord_user_id: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AlertLog(Base):
    __tablename__ = "alert_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    house_id: Mapped[int] = mapped_column(Integer, index=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    item_name: Mapped[str] = mapped_column(String(255))
    scan_ts: Mapped[int] = mapped_column(Integer, index=True)
    min_buyout: Mapped[int] = mapped_column(Integer)
    baseline_median: Mapped[float] = mapped_column(Float)
    z_score: Mapped[float] = mapped_column(Float)
    discount_pct: Mapped[float] = mapped_column(Float)
    sent_to_discord: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Recipe(Base):
    __tablename__ = "recipes"

    recipe_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    spell_id: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str] = mapped_column(String(255), index=True)
    profession: Mapped[str] = mapped_column(String(64), index=True)
    product_item_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    product_qty: Mapped[int] = mapped_column(Integer, default=1)
    reagents: Mapped[list] = mapped_column(JSON, default=list)  # [[item_id, qty], ...]
    skill_req: Mapped[int | None] = mapped_column(Integer, nullable=True)


class EtlRun(Base):
    """Audit record for ETL sync runs (hourly scan, history seed, recipes)."""

    __tablename__ = "etl_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_type: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    items_synced: Mapped[int] = mapped_column(Integer, default=0)
    snapshots_written: Mapped[int] = mapped_column(Integer, default=0)
    alerts_sent: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)


class Trade(Base):
    """Logged buy/sell auction trade for portfolio & FIFO P&L tracking."""

    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint("house_id", "external_id", name="uq_trade_house_external_id"),
        Index("ix_trades_house_item_exec", "house_id", "item_id", "executed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    house_id: Mapped[int] = mapped_column(Integer, index=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    item_name: Mapped[str] = mapped_column(String(255))
    side: Mapped[str] = mapped_column(String(8), index=True)  # "buy" | "sell"
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_copper: Mapped[int] = mapped_column(Integer)
    ah_cut_copper: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual | csv | tsm
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    notes: Mapped[str] = mapped_column(String(255), default="")
    executed_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
