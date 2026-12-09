import logging
from contextlib import asynccontextmanager
from typing import Literal

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine, get_db
from app.models import AlertLog, Item, PriceSnapshot
from app.schemas import WatchlistCreate, WatchlistUpdate
from app.services import market
from app.services import watchlist as watchlist_service
from app.services.analytics import format_copper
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

CREDIT = {"credit": "Data by Umbral Market", "home": "https://umbralmarket.com/forever"}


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


# --- Watchlist CRUD -----------------------------------------------------------


@app.get("/api/watchlist")
def list_watchlist(
    include_market: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[dict]:
    return watchlist_service.list_watchlist(db, include_market=include_market)


@app.get("/api/watchlist/{item_id}")
def get_watchlist_item(item_id: int, db: Session = Depends(get_db)) -> dict:
    watch = watchlist_service.get_watch(db, item_id)
    if watch is None:
        raise HTTPException(status_code=404, detail="Item is not on the watchlist")
    return watch


@app.post("/api/watchlist")
def upsert_watchlist_item(
    payload: WatchlistCreate,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    try:
        watch, created = watchlist_service.upsert_watch(db, payload)
    except watchlist_service.UnknownItemError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return watchlist_service.get_watch(db, watch.item_id)


@app.patch("/api/watchlist/{item_id}")
def update_watchlist_item(
    item_id: int,
    payload: WatchlistUpdate,
    db: Session = Depends(get_db),
) -> dict:
    watch = watchlist_service.update_watch(db, item_id, payload)
    if watch is None:
        raise HTTPException(status_code=404, detail="Item is not on the watchlist")
    return watchlist_service.get_watch(db, item_id)


@app.delete("/api/watchlist/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watchlist_item(item_id: int, db: Session = Depends(get_db)) -> Response:
    if not watchlist_service.delete_watch(db, item_id):
        raise HTTPException(status_code=404, detail="Item is not on the watchlist")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Items --------------------------------------------------------------------


@app.get("/api/items/search")
def search_items(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> dict:
    return {"query": q, "results": market.search_items(db, q, limit=limit)}


@app.get("/api/items/{item_id}")
def get_item(item_id: int, db: Session = Depends(get_db)) -> dict:
    summary = market.get_item_summary(db, item_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return {**summary, **CREDIT}


@app.get("/api/items/{item_id}/history")
def get_item_history(
    item_id: int,
    days: int = Query(default=30, ge=1, le=90),
    granularity: Literal["all", "1d", "1h"] = Query(default="all"),
    db: Session = Depends(get_db),
) -> dict:
    base = select(PriceSnapshot).where(
        PriceSnapshot.house_id == settings.house_id,
        PriceSnapshot.item_id == item_id,
    )
    if granularity != "all":
        base = base.where(PriceSnapshot.granularity == granularity)

    newest = db.scalar(base.order_by(PriceSnapshot.ts.desc()).limit(1))
    if newest is None:
        raise HTTPException(status_code=404, detail="No price history found for item")

    cutoff = newest.ts - days * 86_400
    snaps = db.scalars(base.where(PriceSnapshot.ts >= cutoff).order_by(PriceSnapshot.ts)).all()
    item = db.get(Item, item_id)
    return {
        "item_id": item_id,
        "name": item.name if item else f"Item {item_id}",
        "umbral_url": market.umbral_item_url(item_id),
        **CREDIT,
        "points": [
            {
                "ts": s.ts,
                "granularity": s.granularity,
                "min_buyout": s.min_buyout,
                "market_value": s.market_value,
                "median_price": s.median_price,
                "quantity": s.quantity,
                "sold_per_day": s.sold_per_day,
            }
            for s in snaps
        ],
    }


# --- Analytics ----------------------------------------------------------------


@app.get("/api/sniper/opportunities")
def get_sniper_opportunities(db: Session = Depends(get_db)) -> dict:
    return {
        "house_id": settings.house_id,
        **CREDIT,
        "items": market.list_sniper_opportunities(db),
    }


@app.get("/api/arbitrage/cook-vs-raw")
def get_cook_vs_raw(
    profession: str | None = Query(default=None, pattern="^(cooking|alchemy)$"),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "house_id": settings.house_id,
        "ah_cut_rate": settings.ah_cut_rate,
        **CREDIT,
        "recipes": market.list_craft_arbitrage(db, profession=profession, limit=limit),
    }


@app.get("/api/fishing/zones")
def get_fishing_zones(db: Session = Depends(get_db)) -> dict:
    return {
        "house_id": settings.house_id,
        **CREDIT,
        "zones": market.list_fishing_zones(db),
    }


@app.get("/api/alerts")
def get_recent_alerts(
    limit: int = Query(default=25, ge=1, le=100), db: Session = Depends(get_db)
) -> list[dict]:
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
