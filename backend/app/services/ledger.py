import csv
import hashlib
import io
from collections import defaultdict, deque
from datetime import UTC, datetime

from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Item, PriceSnapshot, Trade
from app.services.analytics import format_copper


def _parse_timestamp(raw: str | None) -> datetime | None:
    if not raw or not raw.strip():
        return None
    val = raw.strip()
    if val.isdigit():
        return datetime.fromtimestamp(int(val), tz=UTC).replace(tzinfo=None)
    try:
        dt = datetime.fromisoformat(val)
    except ValueError as exc:
        raise ValueError(f"Invalid timestamp '{val}'") from exc
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def _resolve_item(
    db: Session,
    *,
    item_id: int | None = None,
    item_name: str | None = None,
) -> tuple[int, str]:
    if item_id is not None:
        item = db.get(Item, item_id)
        if item:
            return item.item_id, item.name
        if item_name:
            return item_id, item_name
        raise ValueError(f"Item {item_id} not found in catalog")

    if item_name:
        cleaned = item_name.strip()
        item = db.scalar(select(Item).where(Item.name.ilike(cleaned)).limit(1))
        if item:
            return item.item_id, item.name
        raise ValueError(f"Item '{cleaned}' not found in catalog")

    raise ValueError("Either item_id or item_name is required")


def create_trade(
    db: Session,
    *,
    house_id: int,
    item_id: int | None = None,
    item_name: str | None = None,
    side: str,
    quantity: int,
    unit_price_copper: int,
    ah_cut_copper: int | None = None,
    source: str = "manual",
    external_id: str | None = None,
    notes: str = "",
    executed_at: datetime | None = None,
) -> Trade:
    normalized_side = side.strip().lower()
    if normalized_side not in {"buy", "sell"}:
        raise ValueError("side must be 'buy' or 'sell'")
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    if unit_price_copper < 0:
        raise ValueError("unit_price_copper cannot be negative")

    resolved_id, resolved_name = _resolve_item(db, item_id=item_id, item_name=item_name)

    if ah_cut_copper is None:
        ah_cut = (
            round(quantity * unit_price_copper * settings.ah_cut_rate)
            if normalized_side == "sell"
            else 0
        )
    else:
        ah_cut = ah_cut_copper

    trade = Trade(
        house_id=house_id,
        item_id=resolved_id,
        item_name=resolved_name,
        side=normalized_side,
        quantity=quantity,
        unit_price_copper=unit_price_copper,
        ah_cut_copper=ah_cut,
        source=source,
        external_id=external_id,
        notes=notes[:255],
        executed_at=executed_at or datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(trade)
    db.commit()
    db.refresh(trade)
    return trade


def list_trades(
    db: Session,
    *,
    house_id: int,
    item_id: int | None = None,
    side: str | None = None,
    limit: int = 200,
) -> list[Trade]:
    stmt = select(Trade).where(Trade.house_id == house_id)
    if item_id is not None:
        stmt = stmt.where(Trade.item_id == item_id)
    if side in {"buy", "sell"}:
        stmt = stmt.where(Trade.side == side)
    stmt = stmt.order_by(desc(Trade.executed_at), desc(Trade.id)).limit(limit)
    return list(db.scalars(stmt).all())


def delete_trade(db: Session, *, house_id: int, trade_id: int) -> bool:
    trade = db.scalar(select(Trade).where(Trade.id == trade_id, Trade.house_id == house_id))
    if not trade:
        return False
    db.delete(trade)
    db.commit()
    return True


def _latest_mark_prices(db: Session, house_id: int, item_ids: list[int]) -> dict[int, int]:
    if not item_ids:
        return {}
    latest_ts = (
        select(
            PriceSnapshot.item_id,
            func.max(PriceSnapshot.ts).label("max_ts"),
        )
        .where(PriceSnapshot.house_id == house_id, PriceSnapshot.item_id.in_(item_ids))
        .group_by(PriceSnapshot.item_id)
        .subquery()
    )
    rows = db.scalars(
        select(PriceSnapshot).join(
            latest_ts,
            (PriceSnapshot.item_id == latest_ts.c.item_id)
            & (PriceSnapshot.ts == latest_ts.c.max_ts),
        ).where(PriceSnapshot.house_id == house_id)
    ).all()
    prices: dict[int, int] = {}
    for snap in rows:
        price = snap.min_buyout if snap.min_buyout > 0 else snap.market_value
        if price > 0:
            prices[snap.item_id] = price
    return prices


def compute_ledger_summary(db: Session, *, house_id: int) -> dict:
    """Compute FIFO realized P&L, open positions, and unrealized mark-to-market P&L."""
    trades = list(
        db.scalars(
            select(Trade)
            .where(Trade.house_id == house_id)
            .order_by(Trade.executed_at.asc(), Trade.id.asc())
        ).all()
    )

    lots_by_item: dict[int, deque[list[int]]] = defaultdict(deque)
    names_by_item: dict[int, str] = {}
    realized_by_item: dict[int, int] = defaultdict(int)
    bought_qty_by_item: dict[int, int] = defaultdict(int)
    sold_qty_by_item: dict[int, int] = defaultdict(int)
    unmatched_sold_by_item: dict[int, int] = defaultdict(int)

    total_bought_copper = 0
    total_sold_net_copper = 0
    total_realized_pnl = 0
    total_unmatched_sold_qty = 0
    sell_count = 0
    winning_sells = 0

    for t in trades:
        names_by_item[t.item_id] = t.item_name
        if t.side == "buy":
            lots_by_item[t.item_id].append([t.quantity, t.unit_price_copper])
            bought_qty_by_item[t.item_id] += t.quantity
            total_bought_copper += t.quantity * t.unit_price_copper
        else:
            sold_qty_by_item[t.item_id] += t.quantity
            gross = t.quantity * t.unit_price_copper
            net_proceeds = gross - t.ah_cut_copper
            total_sold_net_copper += net_proceeds

            remaining = t.quantity
            cost_basis = 0
            queue = lots_by_item[t.item_id]
            while remaining > 0 and queue:
                lot_qty, lot_cost = queue[0]
                take = min(remaining, lot_qty)
                cost_basis += take * lot_cost
                remaining -= take
                if take == lot_qty:
                    queue.popleft()
                else:
                    queue[0][0] -= take

            matched_qty = t.quantity - remaining
            if remaining > 0:
                unmatched_sold_by_item[t.item_id] += remaining
                total_unmatched_sold_qty += remaining

            if matched_qty > 0:
                sell_count += 1
                matched_net = (
                    net_proceeds
                    if matched_qty == t.quantity
                    else round(net_proceeds * (matched_qty / t.quantity))
                )
                pnl = matched_net - cost_basis
                realized_by_item[t.item_id] += pnl
                total_realized_pnl += pnl
                if pnl > 0:
                    winning_sells += 1

    open_item_ids = [iid for iid, q in lots_by_item.items() if sum(x[0] for x in q) > 0]
    mark_prices = _latest_mark_prices(db, house_id, open_item_ids)

    total_unrealized_pnl = 0
    positions = []

    for iid in sorted(names_by_item.keys(), key=lambda x: names_by_item[x].lower()):
        queue = lots_by_item[iid]
        open_qty = sum(x[0] for x in queue)
        open_cost_basis = sum(x[0] * x[1] for x in queue)
        avg_cost = round(open_cost_basis / open_qty) if open_qty > 0 else 0

        mark_price = mark_prices.get(iid, 0)
        if open_qty > 0 and mark_price > 0:
            est_net_value = round(open_qty * mark_price * (1.0 - settings.ah_cut_rate))
            unrealized = est_net_value - open_cost_basis
        else:
            est_net_value = 0
            unrealized = 0

        total_unrealized_pnl += unrealized
        positions.append(
            {
                "item_id": iid,
                "item_name": names_by_item[iid],
                "open_qty": open_qty,
                "avg_cost_copper": avg_cost,
                "avg_cost_formatted": format_copper(avg_cost),
                "open_cost_basis_copper": open_cost_basis,
                "mark_price_copper": mark_price,
                "mark_price_formatted": format_copper(mark_price) if mark_price > 0 else "—",
                "est_net_value_copper": est_net_value,
                "unrealized_pnl_copper": unrealized,
                "unrealized_pnl_formatted": format_copper(unrealized),
                "realized_pnl_copper": realized_by_item[iid],
                "realized_pnl_formatted": format_copper(realized_by_item[iid]),
                "bought_qty": bought_qty_by_item[iid],
                "sold_qty": sold_qty_by_item[iid],
                "unmatched_sold_qty": unmatched_sold_by_item[iid],
            }
        )

    win_rate = round((winning_sells / sell_count) * 100.0, 1) if sell_count > 0 else 0.0

    return {
        "trade_count": len(trades),
        "sell_count": sell_count,
        "win_rate_pct": win_rate,
        "unmatched_sold_qty": total_unmatched_sold_qty,
        "open_positions_count": len(open_item_ids),
        "total_bought_copper": total_bought_copper,
        "total_bought_formatted": format_copper(total_bought_copper),
        "total_sold_net_copper": total_sold_net_copper,
        "total_sold_net_formatted": format_copper(total_sold_net_copper),
        "total_realized_pnl_copper": total_realized_pnl,
        "total_realized_pnl_formatted": format_copper(total_realized_pnl),
        "total_unrealized_pnl_copper": total_unrealized_pnl,
        "total_unrealized_pnl_formatted": format_copper(total_unrealized_pnl),
        "positions": positions,
    }


def _extract_tsm_item_id(row: dict[str, str]) -> int | None:
    item_str = row.get("itemString") or ""
    if item_str.startswith("i:"):
        tail = item_str.split(":", 2)[1]
        if tail.isdigit():
            return int(tail)
    return None


def import_trades_csv(db: Session, *, house_id: int, csv_text: str) -> dict:
    """Import generic or TradeSkillMaster (TSM) Accounting CSV rows with deduplication."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV is empty or missing header row")

    fields = {f.strip() for f in reader.fieldnames if f}
    is_tsm = "itemString" in fields or ("type" in fields and "price" in fields)

    existing_ext_ids = set(
        db.scalars(
            select(Trade.external_id).where(
                Trade.house_id == house_id,
                Trade.external_id.is_not(None),
            )
        ).all()
    )

    imported = 0
    skipped = 0
    errors: list[str] = []

    for idx, raw_row in enumerate(reader, start=2):
        row = {k.strip(): (v.strip() if v is not None else "") for k, v in raw_row.items() if k}
        try:
            if is_tsm:
                raw_type = row.get("type", "").lower()
                side = "buy" if raw_type == "buy" else ("sell" if raw_type in {"sale", "sell"} else "")
                if not side:
                    raise ValueError(f"Unsupported TSM type '{row.get('type')}'")
                item_id = _extract_tsm_item_id(row)
                item_name = row.get("itemName") or None
                qty = int(row.get("quantity") or 0)
                unit_price = int(float(row.get("price") or 0))
                raw_ts = row.get("time", "")
                exec_dt = _parse_timestamp(raw_ts)
                notes = row.get("source") or "TSM import"
                source = "tsm"
            else:
                side = row.get("side", "").lower()
                raw_id = row.get("item_id", "")
                item_id = int(raw_id) if raw_id.isdigit() else None
                item_name = row.get("item_name") or None
                qty = int(row.get("quantity") or 0)
                if row.get("unit_price_copper"):
                    unit_price = int(float(row["unit_price_copper"]))
                elif row.get("price_gold"):
                    unit_price = round(float(row["price_gold"]) * 10_000)
                else:
                    raise ValueError("Missing unit_price_copper or price_gold")
                raw_ts = row.get("executed_at", "")
                exec_dt = _parse_timestamp(raw_ts)
                notes = row.get("notes", "")
                source = "csv"

            resolved_id, resolved_name = _resolve_item(db, item_id=item_id, item_name=item_name)
            ts_key = exec_dt.isoformat() if exec_dt is not None else raw_ts
            digest_input = f"{source}|{resolved_id}|{side}|{qty}|{unit_price}|{ts_key}"
            ext_id = row.get("external_id") or hashlib.sha256(digest_input.encode()).hexdigest()[:32]

            if ext_id in existing_ext_ids:
                skipped += 1
                continue

            try:
                create_trade(
                    db,
                    house_id=house_id,
                    item_id=resolved_id,
                    item_name=resolved_name,
                    side=side,
                    quantity=qty,
                    unit_price_copper=unit_price,
                    source=source,
                    external_id=ext_id,
                    notes=notes,
                    executed_at=exec_dt,
                )
            except IntegrityError:
                db.rollback()
                existing_ext_ids.add(ext_id)
                skipped += 1
                continue
            existing_ext_ids.add(ext_id)
            imported += 1
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(f"Row {idx}: {exc}")

    return {
        "imported": imported,
        "skipped_duplicates": skipped,
        "errors": errors[:20],
    }
