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
