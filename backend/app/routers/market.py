from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import AlertLog, Item, PriceSnapshot
from app.services import catalog, market
from app.services.analytics import format_copper

router = APIRouter(prefix="/api", tags=["market"])

CREDIT = {"credit": "Data by Umbral Market", "home": "https://umbralmarket.com/forever"}


@router.get("/items/facets")
def get_item_facets(db: Session = Depends(get_db)) -> dict:
    return {
        "categories": catalog.list_categories(),
        "professions": catalog.list_professions(db),
    }


@router.get("/items/search")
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


@router.get("/items/{item_id}")
def get_item(item_id: int, db: Session = Depends(get_db)) -> dict:
    summary = market.get_item_summary(db, item_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return {**summary, **CREDIT}


@router.get("/items/{item_id}/history")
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


@router.get("/items/{item_id}/seasonality")
def get_item_seasonality(
    item_id: int,
    days: int = Query(default=30, ge=1, le=90),
    tz: str = Query(default="UTC", max_length=64),
    db: Session = Depends(get_db),
) -> dict:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    if tz.upper() != "UTC":
        try:
            ZoneInfo(tz)
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid timezone: {tz}") from exc

    data = market.get_item_seasonality(db, item_id, days=days, tz_name=tz)
    if data is None:
        raise HTTPException(status_code=404, detail="No price history found for item")
    return {**data, **CREDIT}


@router.get("/sniper/opportunities")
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


@router.get("/arbitrage/cook-vs-raw")
def get_cook_vs_raw_arbitrage(
    profession: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    min_liquidity: float | None = Query(default=None, ge=0, le=100),
    sort_by: Literal["profit", "roi", "confidence"] = Query(default="profit"),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "house_id": settings.house_id,
        **CREDIT,
        "recipes": market.list_craft_arbitrage(
            db,
            profession=profession,
            limit=limit,
            min_liquidity=min_liquidity,
            sort_by=sort_by,
        ),
    }


@router.get("/fishing/zones")
def get_fishing_zones(db: Session = Depends(get_db)) -> dict:
    return {
        "house_id": settings.house_id,
        **CREDIT,
        "zones": market.list_fishing_zones(db),
    }


@router.get("/alerts")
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
