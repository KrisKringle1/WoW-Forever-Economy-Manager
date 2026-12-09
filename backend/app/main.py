import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine, get_db
from app.models import EtlRun, Item, PriceSnapshot, Recipe
from app.routers import backtest, ledger, market, watchlist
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

app.include_router(watchlist.router)
app.include_router(market.router)
app.include_router(ledger.router)
app.include_router(backtest.router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    last_run = db.scalar(
        select(EtlRun)
        .where(EtlRun.run_type == "hourly_scan")
        .order_by(EtlRun.started_at.desc())
        .limit(1)
    )
    return {
        "status": "ok",
        "region": settings.region,
        "realm_set": settings.realm_set,
        "faction": settings.faction,
        "house_id": settings.house_id,
        "attribution": "Data by Umbral Market (https://umbralmarket.com/forever)",
        "catalog": {
            "items": db.scalar(select(func.count(Item.item_id))) or 0,
            "recipes": db.scalar(select(func.count(Recipe.recipe_id))) or 0,
            "snapshots": db.scalar(select(func.count(PriceSnapshot.id))) or 0,
        },
        "last_sync": (
            {
                "status": last_run.status,
                "started_at": last_run.started_at.isoformat(),
                "finished_at": last_run.finished_at.isoformat() if last_run.finished_at else None,
                "items_synced": last_run.items_synced,
                "snapshots_written": last_run.snapshots_written,
                "alerts_sent": last_run.alerts_sent,
                "error_message": last_run.error_message,
            }
            if last_run
            else None
        ),
    }


@app.post("/api/etl/sync")
async def trigger_etl_sync(
    include_history: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    client = UmbralMarketClient()
    seeded_days = 0
    synced_recipes = 0
    has_history = (
        db.scalar(select(PriceSnapshot.id).where(PriceSnapshot.granularity == "1d").limit(1))
        is not None
    )
    has_recipes_sync = (
        db.scalar(
            select(EtlRun.id)
            .where(EtlRun.run_type == "recipes", EtlRun.status == "success")
            .limit(1)
        )
        is not None
    )

    if include_history or not has_history:
        seeded_days = await seed_house_history(db, client)
    if include_history or not has_recipes_sync:
        synced_recipes = await sync_recipes(db, client)

    scan_result = await run_hourly_scan(db, client)
    return {
        "seeded_days": seeded_days,
        "synced_recipes": synced_recipes,
        **scan_result,
    }
