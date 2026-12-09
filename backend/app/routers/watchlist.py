from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import WatchlistCreate, WatchlistUpdate
from app.services import watchlist as watchlist_service

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


@router.get("")
def list_watchlist(
    include_market: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[dict]:
    return watchlist_service.list_watchlist(db, include_market=include_market)


@router.get("/{item_id}")
def get_watchlist_item(item_id: int, db: Session = Depends(get_db)) -> dict:
    watch = watchlist_service.get_watch(db, item_id)
    if watch is None:
        raise HTTPException(status_code=404, detail="Item is not on the watchlist")
    return watch


@router.post("")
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


@router.patch("/{item_id}")
def update_watchlist_item(
    item_id: int,
    payload: WatchlistUpdate,
    db: Session = Depends(get_db),
) -> dict:
    watch = watchlist_service.update_watch(db, item_id, payload)
    if watch is None:
        raise HTTPException(status_code=404, detail="Item is not on the watchlist")
    return watchlist_service.get_watch(db, item_id)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watchlist_item(item_id: int, db: Session = Depends(get_db)) -> Response:
    if not watchlist_service.delete_watch(db, item_id):
        raise HTTPException(status_code=404, detail="Item is not on the watchlist")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
