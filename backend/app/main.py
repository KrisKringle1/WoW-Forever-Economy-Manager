import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine, get_db
from app.models import AlertLog, Item, PriceSnapshot, Recipe, WatchlistItem
from app.services.analytics import (
    FISHING_ZONES,
    compute_craft_arbitrage,
    compute_price_stats,
    format_copper,
)
from app.services.etl import (
    run_hourly_scan,
    seed_default_watchlist,
    seed_house_history,
    sync_recipes,
)
from app.services.umbral_client import UmbralMarketClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def scheduled_ah_sync() -> None:
    db = SessionLocal()
    client = UmbralMarketClient()
    try:
        result = await run_hourly_scan(db, client)
        logger.info("Hourly AH scan complete: %s", result)
    except Exception:
        logger.exception("Scheduled AH scan failed")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_default_watchlist(db)
    finally:
        db.close()

    scheduler.add_job(
        scheduled_ah_sync,
        "interval",
        minutes=settings.poll_interval_minutes,
        id="umbral_hourly_sync",
        replace_existing=True,
    )
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(
    title="Forever Fish & Flip API",
    version="0.1.0",
    description="WoW: Forever Auction House sniper, fishing EV estimator, and Cook vs. Raw arbitrage.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WatchlistCreate(BaseModel):
    item_id: int
    name: str
    category: str = "flip"
    z_threshold: float = 1.5
    discount_pct_threshold: float = 20.0
    notes: str = ""


def _latest_prices_map(db: Session, house_id: int) -> dict[int, PriceSnapshot]:
    latest_ts = db.scalar(
        select(func.max(PriceSnapshot.ts)).where(
            PriceSnapshot.house_id == house_id,
            PriceSnapshot.granularity == "1h",
        )
    )
    if not latest_ts:
        latest_ts = db.scalar(
            select(func.max(PriceSnapshot.ts)).where(PriceSnapshot.house_id == house_id)
        )
    if not latest_ts:
        return {}
    snaps = db.scalars(
        select(PriceSnapshot).where(
            PriceSnapshot.house_id == house_id,
            PriceSnapshot.ts == latest_ts,
        )
    ).all()
    return {s.item_id: s for s in snaps}


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "region": settings.region,
        "realm_set": settings.realm_set,
        "faction": settings.faction,
        "house_id": settings.house_id,
        "attribution": "Data by Umbral Market (https://umbralmarket.com/forever)",
    }


@app.get("/api/watchlist")
def get_watchlist(db: Session = Depends(get_db)) -> list[dict]:
    items = db.scalars(select(WatchlistItem).order_by(WatchlistItem.category, WatchlistItem.name)).all()
    return [
        {
            "item_id": w.item_id,
            "name": w.name,
            "category": w.category,
            "z_threshold": w.z_threshold,
            "discount_pct_threshold": w.discount_pct_threshold,
            "enabled": w.enabled,
            "notes": w.notes,
        }
        for w in items
    ]


@app.post("/api/watchlist")
def upsert_watchlist(payload: WatchlistCreate, db: Session = Depends(get_db)) -> dict:
    existing = db.get(WatchlistItem, payload.item_id)
    if existing:
        existing.name = payload.name
        existing.category = payload.category
        existing.z_threshold = payload.z_threshold
        existing.discount_pct_threshold = payload.discount_pct_threshold
        existing.notes = payload.notes
        existing.enabled = True
    else:
        db.add(WatchlistItem(**payload.model_dump()))
    db.commit()
    return {"status": "saved", "item_id": payload.item_id}


@app.get("/api/sniper/opportunities")
def get_sniper_opportunities(db: Session = Depends(get_db)) -> dict:
    latest_map = _latest_prices_map(db, settings.house_id)
    watchlist = db.scalars(select(WatchlistItem).where(WatchlistItem.enabled.is_(True))).all()
    items_meta = {
        i.item_id: i
        for i in db.scalars(
            select(Item).where(Item.item_id.in_([w.item_id for w in watchlist]))
        ).all()
    }

    opportunities = []
    for watch in watchlist:
        snap = latest_map.get(watch.item_id)
        if not snap or snap.min_buyout <= 0:
            continue
        hist_prices = list(
            db.scalars(
                select(PriceSnapshot.median_price)
                .where(
                    PriceSnapshot.house_id == settings.house_id,
                    PriceSnapshot.item_id == watch.item_id,
                    PriceSnapshot.ts < snap.ts,
                )
                .order_by(PriceSnapshot.ts.desc())
                .limit(30)
            ).all()
        )
        stats = compute_price_stats(snap.min_buyout, hist_prices)
        meta = items_meta.get(watch.item_id)
        opportunities.append(
            {
                "item_id": watch.item_id,
                "name": watch.name,
                "category": watch.category,
                "icon": meta.icon if meta else "",
                "umbral_url": f"https://umbralmarket.com/forever/item/{watch.item_id}",
                "min_buyout": snap.min_buyout,
                "min_buyout_formatted": format_copper(snap.min_buyout),
                "median_30d": stats.median,
                "median_30d_formatted": format_copper(stats.median),
                "z_score": stats.z_score,
                "discount_pct": stats.discount_pct,
                "quantity": snap.quantity,
                "sold_per_day": snap.sold_per_day,
                "is_deal": (
                    stats.sample_count >= 3
                    and (
                        stats.discount_pct >= watch.discount_pct_threshold
                        or (stats.std_dev > 0 and stats.z_score <= -abs(watch.z_threshold))
                    )
                ),
            }
        )

    opportunities.sort(key=lambda x: x["discount_pct"], reverse=True)
    return {
        "house_id": settings.house_id,
        "credit": "Data by Umbral Market",
        "home": "https://umbralmarket.com/forever",
        "items": opportunities,
    }


@app.get("/api/arbitrage/cook-vs-raw")
def get_cook_vs_raw(
    profession: str | None = Query(default=None, pattern="^(cooking|alchemy)$"),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    latest_map = _latest_prices_map(db, settings.house_id)
    price_lookup = {item_id: snap.min_buyout for item_id, snap in latest_map.items() if snap.min_buyout > 0}

    query = select(Recipe)
    if profession:
        query = query.where(Recipe.profession == profession)
    recipes = db.scalars(query).all()

    results = []
    for rec in recipes:
        if not rec.product_item_id:
            continue
        arb = compute_craft_arbitrage(
            recipe_id=rec.recipe_id,
            recipe_name=rec.name,
            profession=rec.profession,
            product_item_id=rec.product_item_id,
            product_qty=rec.product_qty,
            reagents=rec.reagents,
            price_lookup=price_lookup,
            ah_cut_rate=settings.ah_cut_rate,
        )
        if arb is None:
            continue
        results.append(
            {
                "recipe_id": arb.recipe_id,
                "name": arb.recipe_name,
                "profession": arb.profession,
                "product_item_id": arb.product_item_id,
                "umbral_url": f"https://umbralmarket.com/forever/item/{arb.product_item_id}",
                "product_qty": arb.product_qty,
                "reagent_cost": arb.reagent_cost_copper,
                "reagent_cost_formatted": format_copper(arb.reagent_cost_copper),
                "net_revenue": arb.net_revenue_copper,
                "net_revenue_formatted": format_copper(arb.net_revenue_copper),
                "net_profit": arb.net_profit_copper,
                "net_profit_formatted": format_copper(arb.net_profit_copper),
                "roi_pct": arb.roi_pct,
                "sold_per_day": latest_map[arb.product_item_id].sold_per_day
                if arb.product_item_id in latest_map
                else None,
            }
        )

    results.sort(key=lambda r: r["net_profit"], reverse=True)
    return {
        "house_id": settings.house_id,
        "ah_cut_rate": settings.ah_cut_rate,
        "credit": "Data by Umbral Market",
        "home": "https://umbralmarket.com/forever",
        "recipes": results[:limit],
    }


@app.get("/api/fishing/zones")
def get_fishing_zones(db: Session = Depends(get_db)) -> dict:
    latest_map = _latest_prices_map(db, settings.house_id)
    zones_out = []
    for zone in FISHING_ZONES:
        gross_copper_hr = 0.0
        drops_out = []
        for drop in zone["drops"]:
            snap = latest_map.get(drop["item_id"])
            unit_price = snap.min_buyout if snap else 0
            ev_copper = unit_price * drop["expected_per_hour"]
            gross_copper_hr += ev_copper
            drops_out.append(
                {
                    "item_id": drop["item_id"],
                    "name": drop["name"],
                    "umbral_url": f"https://umbralmarket.com/forever/item/{drop['item_id']}",
                    "expected_per_hour": drop["expected_per_hour"],
                    "unit_price": unit_price,
                    "unit_price_formatted": format_copper(unit_price),
                    "ev_copper_per_hour": round(ev_copper),
                    "ev_formatted": format_copper(ev_copper),
                }
            )
        net_copper_hr = round(gross_copper_hr * (1.0 - settings.ah_cut_rate))
        zones_out.append(
            {
                "zone": zone["zone"],
                "level_range": zone["level_range"],
                "notes": zone["notes"],
                "net_ev_copper_per_hour": net_copper_hr,
                "net_ev_formatted": format_copper(net_copper_hr),
                "drops": drops_out,
            }
        )
    zones_out.sort(key=lambda z: z["net_ev_copper_per_hour"], reverse=True)
    return {
        "house_id": settings.house_id,
        "credit": "Data by Umbral Market",
        "home": "https://umbralmarket.com/forever",
        "zones": zones_out,
    }


@app.get("/api/items/{item_id}/history")
def get_item_history(
    item_id: int,
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db),
) -> dict:
    item = db.get(Item, item_id)
    snaps = db.scalars(
        select(PriceSnapshot)
        .where(
            PriceSnapshot.house_id == settings.house_id,
            PriceSnapshot.item_id == item_id,
        )
        .order_by(PriceSnapshot.ts.desc())
        .limit(days)
    ).all()
    if not snaps:
        raise HTTPException(status_code=404, detail="No price history found for item")
    points = [
        {
            "ts": s.ts,
            "granularity": s.granularity,
            "min_buyout": s.min_buyout,
            "market_value": s.market_value,
            "median_price": s.median_price,
            "quantity": s.quantity,
        }
        for s in reversed(snaps)
    ]
    return {
        "item_id": item_id,
        "name": item.name if item else f"Item {item_id}",
        "umbral_url": f"https://umbralmarket.com/forever/item/{item_id}",
        "credit": "Data by Umbral Market",
        "points": points,
    }


@app.get("/api/alerts")
def get_recent_alerts(limit: int = Query(default=25, ge=1, le=100), db: Session = Depends(get_db)) -> list[dict]:
    alerts = db.scalars(select(AlertLog).order_by(AlertLog.created_at.desc()).limit(limit)).all()
    return [
        {
            "id": a.id,
            "item_id": a.item_id,
            "item_name": a.item_name,
            "min_buyout": a.min_buyout,
            "min_buyout_formatted": format_copper(a.min_buyout),
            "baseline_median": a.baseline_median,
            "z_score": a.z_score,
            "discount_pct": a.discount_pct,
            "sent_to_discord": a.sent_to_discord,
            "created_at": a.created_at.isoformat(),
        }
        for a in alerts
    ]


@app.post("/api/etl/sync")
async def trigger_etl_sync(
    include_history: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    client = UmbralMarketClient()
    seeded_days = 0
    synced_recipes = 0
    if include_history:
        seeded_days = await seed_house_history(db, client)
        synced_recipes = await sync_recipes(db, client)
    scan_result = await run_hourly_scan(db, client)
    return {
        "seeded_days": seeded_days,
        "synced_recipes": synced_recipes,
        **scan_result,
    }
