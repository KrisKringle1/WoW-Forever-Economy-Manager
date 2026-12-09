import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AlertLog, Item, PriceSnapshot, Recipe, WatchlistItem
from app.services.analytics import compute_price_stats, should_trigger_sniper
from app.services.discord import send_discord_sniper_alert
from app.services.umbral_client import UmbralMarketClient

logger = logging.getLogger(__name__)

# Default Level 50 Rogue Fishing & Flipping Watchlist (verified WoW: Forever IDs)
DEFAULT_WATCHLIST = [
    {"item_id": 13926, "name": "Golden Pearl", "category": "pearl", "z_threshold": 1.4, "discount_pct_threshold": 18.0, "notes": "Clam/trunk jackpot"},
    {"item_id": 13422, "name": "Stonescale Eel", "category": "fishing", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "Tank flask/oil staple"},
    {"item_id": 13423, "name": "Stonescale Oil", "category": "alchemy", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "Cook vs raw alchemy"},
    {"item_id": 6358, "name": "Oily Blackmouth", "category": "fishing", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "Free Action Potion mat"},
    {"item_id": 6359, "name": "Firefin Snapper", "category": "fishing", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "Fire Oil mat"},
    {"item_id": 6522, "name": "Deviate Fish", "category": "fishing", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "Savory Deviate Delight mat"},
    {"item_id": 6657, "name": "Savory Deviate Delight", "category": "cooking", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "PvP consumable"},
    {"item_id": 3818, "name": "Fadeleaf", "category": "rogue", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "Blind reagent"},
    {"item_id": 2452, "name": "Swiftthistle", "category": "rogue", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "Thistle Tea / Swiftness"},
    {"item_id": 4655, "name": "Giant Clam Meat", "category": "fishing", "z_threshold": 1.5, "discount_pct_threshold": 20.0, "notes": "High-value clam meat"},
    {"item_id": 7974, "name": "Zesty Clam Meat", "category": "fishing", "z_threshold": 1.5, "discount_pct_threshold": 25.0, "notes": "Clamlette Surprise mat"},
]


def seed_default_watchlist(db: Session) -> int:
    existing_ids = set(db.scalars(select(WatchlistItem.item_id)).all())
    added = 0
    for entry in DEFAULT_WATCHLIST:
        if entry["item_id"] not in existing_ids:
            db.add(WatchlistItem(**entry))
            added += 1
    if added:
        db.commit()
    return added


async def sync_recipes(db: Session, client: UmbralMarketClient) -> int:
    count = 0
    for profession in ("cooking", "alchemy"):
        data = await client.get_recipes(profession=profession)
        for rec in data.get("recipes", []):
            if not rec.get("product") or not rec.get("reagents"):
                continue
            existing = db.get(Recipe, rec["recipe"]) if rec.get("recipe") else None
            if not rec.get("recipe"):
                continue
            if existing is None:
                db.add(
                    Recipe(
                        recipe_id=rec["recipe"],
                        spell_id=rec.get("spell") or 0,
                        name=rec["name"],
                        profession=rec["profession"],
                        product_item_id=rec["product"],
                        product_qty=rec.get("qty") or 1,
                        reagents=rec["reagents"],
                        skill_req=rec.get("skill"),
                    )
                )
                count += 1
            else:
                existing.name = rec["name"]
                existing.product_item_id = rec["product"]
                existing.product_qty = rec.get("qty") or 1
                existing.reagents = rec["reagents"]
    db.commit()
    return count


async def seed_house_history(db: Session, client: UmbralMarketClient) -> int:
    """Bootstrap up to 90 days of daily history from /api/forever/v1/history."""
    data = await client.get_house_history(region=settings.region, house_id=settings.house_id)
    days: list[int] = data.get("days", [])
    items_map: dict[str, list[list[int] | None]] = data.get("items", {})

    # Only seed last 35 days for fast startup & 7d/30d rolling windows
    cutoff_idx = max(0, len(days) - 35)
    days_slice = days[cutoff_idx:]

    batch: list[dict] = []
    for item_id_str, series in items_map.items():
        item_id = int(item_id_str)
        series_slice = series[cutoff_idx:]
        for ts, point in zip(days_slice, series_slice):
            if point is None:
                continue
            minp, mkt, med, qty = point
            batch.append(
                {
                    "house_id": settings.house_id,
                    "item_id": item_id,
                    "ts": ts,
                    "granularity": "1d",
                    "min_buyout": minp,
                    "market_value": mkt,
                    "median_price": med,
                    "quantity": qty,
                    "num_auctions": 0,
                }
            )
        if len(batch) >= 5000:
            _upsert_snapshots(db, batch)
            batch.clear()
    if batch:
        _upsert_snapshots(db, batch)
    return len(days_slice)


def _upsert_snapshots(db: Session, rows: list[dict]) -> None:
    if not rows:
        return
    if settings.database_url.startswith("sqlite"):
        stmt = sqlite_insert(PriceSnapshot).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["house_id", "item_id", "ts", "granularity"],
            set_={
                "min_buyout": stmt.excluded.min_buyout,
                "market_value": stmt.excluded.market_value,
                "median_price": stmt.excluded.median_price,
                "quantity": stmt.excluded.quantity,
                "num_auctions": stmt.excluded.num_auctions,
                "sold_per_day": stmt.excluded.sold_per_day,
                "sale_rate": stmt.excluded.sale_rate,
            },
        )
        db.execute(stmt)
        db.commit()
    else:
        for row in rows:
            db.merge(PriceSnapshot(**row))
        db.commit()


async def run_hourly_scan(db: Session, client: UmbralMarketClient) -> dict:
    """Fetch latest hourly AH scan, persist snapshots, and evaluate sniper alerts."""
    seed_default_watchlist(db)
    data = await client.get_items(
        region=settings.region,
        realm_set=settings.realm_set,
        faction=settings.faction,
    )
    fields: list[str] = data["fields"]
    idx = {name: i for i, name in enumerate(fields)}
    scan_ts: int = data["ts"]
    house_id: int = data["house"]

    # Upsert plain items (bkey == "")
    item_batch: list[dict] = []
    snap_batch: list[dict] = []
    latest_by_item: dict[int, dict] = {}

    for row in data["rows"]:
        if row[idx["bkey"]] != "":
            continue
        item_id = int(row[idx["id"]])
        item_name = str(row[idx["name"]])
        icon = str(row[idx["icon"]] or "")
        item_batch.append(
            {
                "item_id": item_id,
                "name": item_name,
                "quality": int(row[idx["q"]] or 1),
                "icon": icon,
                "item_class": int(row[idx["cls"]] or 0),
                "item_subclass": int(row[idx["sub"]] or 0),
                "item_level": int(row[idx["ilvl"]] or 0),
            }
        )
        snap = {
            "house_id": house_id,
            "item_id": item_id,
            "ts": scan_ts,
            "granularity": "1h",
            "min_buyout": int(row[idx["minp"]] or 0),
            "market_value": int(row[idx["mkt"]] or 0),
            "median_price": int(row[idx["med"]] or 0),
            "quantity": int(row[idx["qty"]] or 0),
            "num_auctions": int(row[idx["n"]] or 0),
            "sold_per_day": row[idx["sold_per_day"]],
            "sale_rate": row[idx["sale_rate"]],
        }
        snap_batch.append(snap)
        latest_by_item[item_id] = {**snap, "name": item_name, "icon": icon}

    if settings.database_url.startswith("sqlite"):
        for chunk_start in range(0, len(item_batch), 1000):
            chunk = item_batch[chunk_start : chunk_start + 1000]
            stmt = sqlite_insert(Item).values(chunk)
            stmt = stmt.on_conflict_do_update(
                index_elements=["item_id"],
                set_={"name": stmt.excluded.name, "icon": stmt.excluded.icon},
            )
            db.execute(stmt)
        db.commit()
    else:
        for item_row in item_batch:
            db.merge(Item(**item_row))
        db.commit()

    for chunk_start in range(0, len(snap_batch), 2000):
        _upsert_snapshots(db, snap_batch[chunk_start : chunk_start + 2000])

    # Evaluate sniper alerts on active watchlist
    watchlist = db.scalars(select(WatchlistItem).where(WatchlistItem.enabled.is_(True))).all()
    alerts_triggered = 0
    cooldown_cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(
        hours=settings.alert_cooldown_hours
    )

    for watch in watchlist:
        live = latest_by_item.get(watch.item_id)
        if not live or live["min_buyout"] <= 0:
            continue

        # Use last 30 days of 1d snapshots (or 1h snapshots if 1d not seeded yet)
        hist_prices = list(
            db.scalars(
                select(PriceSnapshot.median_price)
                .where(
                    PriceSnapshot.house_id == house_id,
                    PriceSnapshot.item_id == watch.item_id,
                    PriceSnapshot.ts < scan_ts,
                )
                .order_by(PriceSnapshot.ts.desc())
                .limit(30)
            ).all()
        )

        stats = compute_price_stats(live["min_buyout"], hist_prices)
        if not should_trigger_sniper(
            stats,
            z_threshold=watch.z_threshold,
            discount_pct_threshold=watch.discount_pct_threshold,
        ):
            continue

        recent_alert = db.scalar(
            select(AlertLog).where(
                AlertLog.house_id == house_id,
                AlertLog.item_id == watch.item_id,
                AlertLog.created_at >= cooldown_cutoff,
            )
        )
        if recent_alert:
            continue

        sent = await send_discord_sniper_alert(
            item_id=watch.item_id,
            item_name=live["name"],
            icon=live["icon"],
            min_buyout=live["min_buyout"],
            quantity=live["quantity"],
            stats=stats,
        )
        db.add(
            AlertLog(
                house_id=house_id,
                item_id=watch.item_id,
                item_name=live["name"],
                scan_ts=scan_ts,
                min_buyout=live["min_buyout"],
                baseline_median=stats.median,
                z_score=stats.z_score,
                discount_pct=stats.discount_pct,
                sent_to_discord=sent,
            )
        )
        alerts_triggered += 1

    db.commit()
    return {
        "house_id": house_id,
        "scan_ts": scan_ts,
        "items_synced": len(item_batch),
        "alerts_triggered": alerts_triggered,
    }
