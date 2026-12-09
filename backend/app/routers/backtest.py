from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.schemas import BacktestRequest
from app.services import backtest

router = APIRouter(prefix="/api/backtest", tags=["backtest"])


@router.post("")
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
