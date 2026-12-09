from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class WatchlistCreate(BaseModel):
    item_id: int = Field(gt=0)
    # Optional: resolved from the synced item catalog when omitted.
    name: str | None = Field(default=None, max_length=255)
    category: str = Field(default="flip", max_length=64)
    z_threshold: float = Field(default=1.5, gt=0, le=10)
    discount_pct_threshold: float = Field(default=20.0, gt=0, lt=100)
    enabled: bool = True
    notes: str = Field(default="", max_length=255)


class WatchlistUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    category: str | None = Field(default=None, max_length=64)
    z_threshold: float | None = Field(default=None, gt=0, le=10)
    discount_pct_threshold: float | None = Field(default=None, gt=0, lt=100)
    enabled: bool | None = None
    notes: str | None = Field(default=None, max_length=255)


class TradeCreate(BaseModel):
    item_id: int | None = Field(default=None, gt=0)
    item_name: str | None = Field(default=None, max_length=255)
    side: Literal["buy", "sell"]
    quantity: int = Field(gt=0)
    unit_price_copper: int = Field(ge=0)
    ah_cut_copper: int | None = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=255)
    executed_at: datetime | None = None


class TradeCsvImport(BaseModel):
    csv_text: str = Field(min_length=1)


class BacktestRequest(BaseModel):
    item_id: int = Field(gt=0)
    days: int = Field(default=30, ge=1, le=90)
    max_z_score: float = Field(default=-1.5, ge=-10.0, le=0.0)
    min_discount_pct: float = Field(default=15.0, ge=0.0, lt=100.0)
    min_sold_per_day: float = Field(default=0.0, ge=0.0)
    take_profit_vs_median_pct: float = Field(default=100.0, ge=50.0, le=300.0)
    max_hold_hours: int = Field(default=72, ge=1, le=720)
    stop_loss_pct: float | None = Field(default=None, gt=0.0, lt=100.0)
    initial_capital_copper: int = Field(default=1_000_000, gt=0)
    position_size_pct: float = Field(default=25.0, gt=0.0, le=100.0)
