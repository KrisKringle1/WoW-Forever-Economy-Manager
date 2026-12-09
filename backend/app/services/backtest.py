from collections import deque

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Item, PriceSnapshot
from app.services.analytics import compute_price_stats, format_copper


def run_backtest(
    db: Session,
    *,
    house_id: int,
    item_id: int,
    days: int = 30,
    max_z_score: float = -1.5,
    min_discount_pct: float = 15.0,
    min_sold_per_day: float = 0.0,
    take_profit_vs_median_pct: float = 100.0,
    max_hold_hours: int = 72,
    stop_loss_pct: float | None = None,
    initial_capital_copper: int = 1_000_000,
    position_size_pct: float = 25.0,
) -> dict:
    item = db.get(Item, item_id)
    item_name = item.name if item else f"Item {item_id}"

    base_1h = select(PriceSnapshot).where(
        PriceSnapshot.house_id == house_id,
        PriceSnapshot.item_id == item_id,
        PriceSnapshot.granularity == "1h",
    )
    snaps = list(db.scalars(base_1h.order_by(PriceSnapshot.ts)).all())
    granularity = "1h"
    if len(snaps) < 5:
        base_any = select(PriceSnapshot).where(
            PriceSnapshot.house_id == house_id,
            PriceSnapshot.item_id == item_id,
        )
        snaps = list(db.scalars(base_any.order_by(PriceSnapshot.ts)).all())
        granularity = "mixed"

    if snaps:
        cutoff = snaps[-1].ts - days * 86_400
        snaps = [s for s in snaps if s.ts >= cutoff and s.min_buyout > 0]

    if len(snaps) < 4:
        raise ValueError(f"Not enough price snapshots ({len(snaps)}) for item {item_id} to backtest")

    lookback: deque[int] = deque(maxlen=168 if granularity == "1h" else 14)
    cash = initial_capital_copper
    open_pos: dict | None = None
    trades: list[dict] = []
    equity_curve: list[dict] = []

    peak_equity = float(initial_capital_copper)
    max_drawdown_pct = 0.0

    for snap in snaps:
        price = snap.min_buyout

        if len(lookback) >= 3:
            stats = compute_price_stats(price, list(lookback))

            if open_pos is not None:
                hold_hours = (snap.ts - open_pos["entry_ts"]) / 3600.0
                target_price = stats.median * (take_profit_vs_median_pct / 100.0)
                stop_price = (
                    open_pos["entry_price"] * (1.0 - stop_loss_pct / 100.0)
                    if stop_loss_pct is not None
                    else None
                )

                exit_reason = None
                if price >= target_price:
                    exit_reason = "take_profit"
                elif stop_price is not None and price <= stop_price:
                    exit_reason = "stop_loss"
                elif hold_hours >= max_hold_hours:
                    exit_reason = "time_stop"

                if exit_reason:
                    gross = open_pos["qty"] * price
                    net_proceeds = round(gross * (1.0 - settings.ah_cut_rate))
                    cost = open_pos["qty"] * open_pos["entry_price"]
                    pnl = net_proceeds - cost
                    cash += net_proceeds
                    trades.append(
                        {
                            "entry_ts": open_pos["entry_ts"],
                            "exit_ts": snap.ts,
                            "qty": open_pos["qty"],
                            "entry_price_copper": open_pos["entry_price"],
                            "entry_price_formatted": format_copper(open_pos["entry_price"]),
                            "exit_price_copper": price,
                            "exit_price_formatted": format_copper(price),
                            "hold_hours": round(hold_hours, 1),
                            "pnl_copper": pnl,
                            "pnl_formatted": format_copper(pnl),
                            "exit_reason": exit_reason,
                        }
                    )
                    open_pos = None

            if open_pos is None:
                sold_ok = min_sold_per_day <= 0 or (snap.sold_per_day or 0.0) >= min_sold_per_day
                if (
                    stats.z_score <= max_z_score
                    and stats.discount_pct >= min_discount_pct
                    and sold_ok
                ):
                    alloc = min(cash, round(cash * (position_size_pct / 100.0)))
                    qty = alloc // price
                    if qty >= 1:
                        cash -= qty * price
                        open_pos = {
                            "entry_ts": snap.ts,
                            "entry_price": price,
                            "qty": qty,
                        }

        mtm = round(open_pos["qty"] * price * (1.0 - settings.ah_cut_rate)) if open_pos else 0
        equity = cash + mtm
        peak_equity = max(peak_equity, float(equity))
        if peak_equity > 0:
            dd = ((peak_equity - equity) / peak_equity) * 100.0
            max_drawdown_pct = max(max_drawdown_pct, dd)

        equity_curve.append(
            {
                "ts": snap.ts,
                "equity_copper": equity,
                "cash_copper": cash,
                "price_copper": price,
            }
        )
        lookback.append(price)

    final_equity = equity_curve[-1]["equity_copper"]
    total_return_copper = final_equity - initial_capital_copper
    total_return_pct = (
        round((total_return_copper / initial_capital_copper) * 100.0, 2)
        if initial_capital_copper > 0
        else 0.0
    )
    wins = sum(1 for t in trades if t["pnl_copper"] > 0)
    win_rate_pct = round((wins / len(trades)) * 100.0, 1) if trades else 0.0
    avg_hold_hours = (
        round(sum(t["hold_hours"] for t in trades) / len(trades), 1) if trades else 0.0
    )

    return {
        "item_id": item_id,
        "item_name": item_name,
        "granularity": granularity,
        "snapshots_evaluated": len(snaps),
        "initial_capital_copper": initial_capital_copper,
        "initial_capital_formatted": format_copper(initial_capital_copper),
        "final_equity_copper": final_equity,
        "final_equity_formatted": format_copper(final_equity),
        "total_return_copper": total_return_copper,
        "total_return_formatted": format_copper(total_return_copper),
        "total_return_pct": total_return_pct,
        "trade_count": len(trades),
        "win_rate_pct": win_rate_pct,
        "max_drawdown_pct": round(max_drawdown_pct, 2),
        "avg_hold_hours": avg_hold_hours,
        "open_position": open_pos,
        "equity_curve": equity_curve,
        "trades": trades,
    }
