from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.schemas import TradeCreate, TradeCsvImport
from app.services import ledger
from app.services.analytics import format_copper

router = APIRouter(prefix="/api/ledger", tags=["ledger"])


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


@router.get("")
def get_ledger(
    item_id: int | None = Query(default=None, gt=0),
    side: Literal["buy", "sell"] | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> list[dict]:
    trades = ledger.list_trades(
        db, house_id=settings.house_id, item_id=item_id, side=side, limit=limit
    )
    return [_serialize_trade(t) for t in trades]


@router.post("", status_code=status.HTTP_201_CREATED)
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


@router.delete("/{trade_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ledger_trade(trade_id: int, db: Session = Depends(get_db)) -> Response:
    deleted = ledger.delete_trade(db, house_id=settings.house_id, trade_id=trade_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Trade not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/summary")
def get_ledger_summary(db: Session = Depends(get_db)) -> dict:
    return {
        "house_id": settings.house_id,
        **ledger.compute_ledger_summary(db, house_id=settings.house_id),
    }


@router.post("/import")
def import_ledger_csv(payload: TradeCsvImport, db: Session = Depends(get_db)) -> dict:
    try:
        return ledger.import_trades_csv(db, house_id=settings.house_id, csv_text=payload.csv_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
