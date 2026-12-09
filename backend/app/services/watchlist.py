"""Watchlist CRUD + Discord alert subscriptions, shared by the REST API and the Discord bot."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AlertSubscription, Item, WatchlistItem
from app.schemas import WatchlistCreate, WatchlistUpdate
from app.services.market import latest_prices_map, market_summary_and_stats


class UnknownItemError(LookupError):
    """Raised when an item id is not in the synced catalog and no name was supplied."""


def serialize_watch(watch: WatchlistItem, market: dict | None = None) -> dict:
    data = {
        "item_id": watch.item_id,
        "name": watch.name,
        "category": watch.category,
        "z_threshold": watch.z_threshold,
        "discount_pct_threshold": watch.discount_pct_threshold,
        "enabled": watch.enabled,
        "notes": watch.notes,
    }
    if market is not None:
        data["market"] = market
    return data


def _with_market(db: Session, watches: list[WatchlistItem]) -> list[dict]:
    house_id = settings.house_id
    ids = [w.item_id for w in watches]
    latest = latest_prices_map(db, house_id, ids)
    items = {i.item_id: i for i in db.scalars(select(Item).where(Item.item_id.in_(ids))).all()}
    out = []
    for w in watches:
        market, _ = market_summary_and_stats(
            db, house_id, w.item_id, latest.get(w.item_id), item=items.get(w.item_id), name=w.name
        )
        out.append(serialize_watch(w, market))
    return out


def list_watchlist(db: Session, include_market: bool = True) -> list[dict]:
    watches = list(
        db.scalars(select(WatchlistItem).order_by(WatchlistItem.category, WatchlistItem.name)).all()
    )
    if not include_market:
        return [serialize_watch(w) for w in watches]
    return _with_market(db, watches)


def get_watch(db: Session, item_id: int, include_market: bool = True) -> dict | None:
    watch = db.get(WatchlistItem, item_id)
    if watch is None:
        return None
    return _with_market(db, [watch])[0] if include_market else serialize_watch(watch)


def upsert_watch(db: Session, payload: WatchlistCreate) -> tuple[WatchlistItem, bool]:
    """Create or replace a watchlist entry. Returns (watch, created)."""
    name = payload.name
    if not name:
        item = db.get(Item, payload.item_id)
        if item is None:
            raise UnknownItemError(f"Item {payload.item_id} not found in catalog; provide a name")
        name = item.name

    fields = payload.model_dump(exclude={"item_id", "name"})
    watch = db.get(WatchlistItem, payload.item_id)
    created = watch is None
    if created:
        watch = WatchlistItem(item_id=payload.item_id, name=name, **fields)
        db.add(watch)
    else:
        watch.name = name
        for key, value in fields.items():
            setattr(watch, key, value)
    db.commit()
    db.refresh(watch)
    return watch, created


def update_watch(db: Session, item_id: int, payload: WatchlistUpdate) -> WatchlistItem | None:
    watch = db.get(WatchlistItem, item_id)
    if watch is None:
        return None
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(watch, key, value)
    db.commit()
    db.refresh(watch)
    return watch


def delete_watch(db: Session, item_id: int) -> bool:
    watch = db.get(WatchlistItem, item_id)
    if watch is None:
        return False
    db.delete(watch)
    db.execute(delete(AlertSubscription).where(AlertSubscription.item_id == item_id))
    db.commit()
    return True


# --- Discord DM subscriptions -------------------------------------------------


def subscribe_user(db: Session, item_id: int, discord_user_id: str) -> bool:
    """Subscribe a Discord user to DM alerts for an item. Returns False if already subscribed."""
    exists = db.scalar(
        select(AlertSubscription).where(
            AlertSubscription.item_id == item_id,
            AlertSubscription.discord_user_id == discord_user_id,
        )
    )
    if exists:
        return False
    db.add(AlertSubscription(item_id=item_id, discord_user_id=discord_user_id))
    db.commit()
    return True


def unsubscribe_user(db: Session, item_id: int, discord_user_id: str) -> bool:
    result = db.execute(
        delete(AlertSubscription).where(
            AlertSubscription.item_id == item_id,
            AlertSubscription.discord_user_id == discord_user_id,
        )
    )
    db.commit()
    return result.rowcount > 0


def subscribers_for_item(db: Session, item_id: int) -> list[str]:
    return list(
        db.scalars(
            select(AlertSubscription.discord_user_id).where(AlertSubscription.item_id == item_id)
        ).all()
    )


def user_subscriptions(db: Session, discord_user_id: str) -> set[int]:
    return set(
        db.scalars(
            select(AlertSubscription.item_id).where(
                AlertSubscription.discord_user_id == discord_user_id
            )
        ).all()
    )
