import logging
from contextlib import asynccontextmanager
from typing import Literal

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine, get_db
from app.models import AlertLog, EtlRun, Item, PriceSnapshot, Recipe
from app.schemas import (
    BacktestRequest,
    TradeCreate,
    TradeCsvImport,
    WatchlistCreate,
    WatchlistUpdate,
)
from app.services import backtest, catalog, ledger, market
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


@app.get("/api/items/facets")
def get_item_facets(db: Session = Depends(get_db)) -> dict:
    return {
        "categories": catalog.list_categories(),
        "professions": catalog.list_professions(db),
    }


@app.get("/api/items/search")
def search_items(
    q: str = Query(default="", max_length=100),
    category: str | None = Query(default=None, max_length=64),
    profession: str | None = Query(default=None, max_length=64),
    profession_role: Literal["all", "output", "reagent"] = Query(default="all"),
    quality: int | None = Query(default=None, ge=0, le=5),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> dict:
    if not q.strip() and not category and not profession and quality is None:
        raise HTTPException(
            status_code=422,
            detail="Provide at least one filter: q, category, profession, or quality",
        )
    return {
        "query": q,
        "category": category,
        "profession": profession,
        "results": market.search_items(
            db,
            q=q,
            limit=limit,
            category=category,
            profession=profession,
            profession_role=profession_role,
            quality=quality,
        ),
    }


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


@app.get("/api/items/{item_id}/seasonality")
def get_item_seasonality(
    item_id: int,
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db),
) -> dict:
    data = market.get_item_seasonality(db, item_id, days=days)
    if data is None:
        raise HTTPException(status_code=404, detail="No price history found for item")
    return {**data, **CREDIT}


# --- Analytics ----------------------------------------------------------------


@app.get("/api/sniper/opportunities")
def get_sniper_opportunities(
    min_liquidity: float | None = Query(default=None, ge=0, le=100),
    sort_by: Literal["discount", "confidence"] = Query(default="discount"),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "house_id": settings.house_id,
        **CREDIT,
        "items": market.list_sniper_opportunities(
            db, min_liquidity=min_liquidity, sort_by=sort_by
        ),
    }


@app.get("/api/arbitrage/cook-vs-raw")
def get_cook_vs_raw(
    profession: str | None = Query(default=None, max_length=64),
    min_liquidity: float | None = Query(default=None, ge=0, le=100),
    sort_by: Literal["profit", "roi", "confidence"] = Query(default="profit"),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "house_id": settings.house_id,
        "ah_cut_rate": settings.ah_cut_rate,
        **CREDIT,
        "recipes": market.list_craft_arbitrage(
            db,
            profession=profession,
            limit=limit,
            min_liquidity=min_liquidity,
            sort_by=sort_by,
        ),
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
    has_history = db.scalar(
        select(PriceSnapshot.id).where(PriceSnapshot.granularity == "1d").limit(1)
    ) is not None
    has_recipes_sync = db.scalar(
        select(EtlRun.id)
        .where(EtlRun.run_type == "recipes", EtlRun.status == "success")
        .limit(1)
    ) is not None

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


def _serialize_trade(t) -> dict:
    return {
        "id": t.id,
        "house_id": t.house_id,
        "item_id": t.item_id,
        "item_name": t.item_name,
        "side": t.side,
        "quantity": t.quantity,
        "unit_price_copper": t.unit_price_copper,
        "unit_price_formatted": format_copper(t.unit_price_copper),
        "ah_cut_copper": t.ah_cut_copper,
        "total_copper": t.quantity * t.unit_price_copper,
        "total_formatted": format_copper(t.quantity * t.unit_price_copper),
        "source": t.source,
        "notes": t.notes,
        "executed_at": t.executed_at.isoformat(),
        "created_at": t.created_at.isoformat(),
    }


@app.get("/api/ledger")
def get_ledger(
    item_id: int | None = Query(default=None, gt=0),
    side: Literal["buy", "sell"] | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> list[dict]:
    trades = ledger.list_trades(db, house_id=settings.house_id, item_id=item_id, side=side, limit=limit)
    return [_serialize_trade(t) for t in trades]


@app.post("/api/ledger", status_code=status.HTTP_201_CREATED)
def create_ledger_trade(payload: TradeCreate, db: Session = Depends(get_db)) -> dict:
    try:
        trade = ledger.create_trade(
            db,
            house_id=settings.house_id,
            item_id=payload.item_id,
            item_name=payload.item_name,
            side=payload.side,
            quantity=payload.quantity,
            unit_price_copper=payload.unit_price_copper,
            ah_cut_copper=payload.ah_cut_copper,
            notes=payload.notes,
            executed_at=payload.executed_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_trade(trade)


@app.delete("/api/ledger/{trade_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ledger_trade(trade_id: int, db: Session = Depends(get_db)) -> Response:
    deleted = ledger.delete_trade(db, house_id=settings.house_id, trade_id=trade_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Trade not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/ledger/summary")
def get_ledger_summary(db: Session = Depends(get_db)) -> dict:
    return {
        "house_id": settings.house_id,
        **ledger.compute_ledger_summary(db, house_id=settings.house_id),
    }


@app.post("/api/ledger/import")
def import_ledger_csv(payload: TradeCsvImport, db: Session = Depends(get_db)) -> dict:
    try:
        return ledger.import_trades_csv(db, house_id=settings.house_id, csv_text=payload.csv_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/backtest")
def run_strategy_backtest(payload: BacktestRequest, db: Session = Depends(get_db)) -> dict:
    try:
        return {
            "house_id": settings.house_id,
            **backtest.run_backtest(
                db,
                house_id=settings.house_id,
                item_id=payload.item_id,
                days=payload.days,
                max_z_score=payload.max_z_score,
                min_discount_pct=payload.min_discount_pct,
                min_sold_per_day=payload.min_sold_per_day,
                take_profit_vs_median_pct=payload.take_profit_vs_median_pct,
                max_hold_hours=payload.max_hold_hours,
                stop_loss_pct=payload.stop_loss_pct,
                initial_capital_copper=payload.initial_capital_copper,
                position_size_pct=payload.position_size_pct,
            ),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
