"""Read-side market queries shared by the REST API and the Discord bot."""

from typing import Literal

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Item, PriceSnapshot, Recipe, WatchlistItem
from app.services.analytics import (
    FISHING_ZONES,
    CraftRecipeSpec,
    PriceStats,
    compute_liquidity_score,
    compute_price_stats,
    compute_seasonality,
    format_copper,
    resolve_craft_dag,
    should_trigger_sniper,
)
from app.services.catalog import (
    category_label_for_item,
    category_predicate,
    item_professions_map,
    profession_item_ids,
)

HISTORY_WINDOW = 30


def umbral_item_url(item_id: int) -> str:
    return f"https://umbralmarket.com/forever/item/{item_id}"


def icon_url(icon: str) -> str:
    return f"https://wow.zamimg.com/images/wow/icons/large/{icon}.jpg" if icon else ""


def latest_scan_ts(db: Session, house_id: int) -> int | None:
    """Timestamp of the latest hourly scan (falls back to the latest daily snapshot)."""
    ts = db.scalar(
        select(func.max(PriceSnapshot.ts)).where(
            PriceSnapshot.house_id == house_id,
            PriceSnapshot.granularity == "1h",
        )
    )
    if ts:
        return ts
    return db.scalar(select(func.max(PriceSnapshot.ts)).where(PriceSnapshot.house_id == house_id))


def latest_prices_map(
    db: Session, house_id: int, item_ids: list[int] | None = None
) -> dict[int, PriceSnapshot]:
    ts = latest_scan_ts(db, house_id)
    if not ts:
        return {}
    query = select(PriceSnapshot).where(PriceSnapshot.house_id == house_id, PriceSnapshot.ts == ts)
    if item_ids is not None:
        if not item_ids:
            return {}
        query = query.where(PriceSnapshot.item_id.in_(item_ids))
    return {s.item_id: s for s in db.scalars(query).all()}


def historical_medians(db: Session, house_id: int, item_id: int, before_ts: int) -> list[int]:
    return list(
        db.scalars(
            select(PriceSnapshot.median_price)
            .where(
                PriceSnapshot.house_id == house_id,
                PriceSnapshot.item_id == item_id,
                PriceSnapshot.ts < before_ts,
            )
            .order_by(PriceSnapshot.ts.desc())
            .limit(HISTORY_WINDOW)
        ).all()
    )


def _latest_item_snapshot(db: Session, house_id: int, item_id: int) -> PriceSnapshot | None:
    return db.scalar(
        select(PriceSnapshot)
        .where(PriceSnapshot.house_id == house_id, PriceSnapshot.item_id == item_id)
        .order_by(PriceSnapshot.ts.desc(), PriceSnapshot.granularity.desc())  # "1h" > "1d"
        .limit(1)
    )


def build_market_summary(
    db: Session,
    house_id: int,
    item_id: int,
    snap: PriceSnapshot | None,
    item: Item | None = None,
    name: str | None = None,
) -> dict:
    """Live price + rolling 30-sample stats for an item. Price fields are None without data."""
    return market_summary_and_stats(db, house_id, item_id, snap, item=item, name=name)[0]


def market_summary_and_stats(
    db: Session,
    house_id: int,
    item_id: int,
    snap: PriceSnapshot | None,
    item: Item | None = None,
    name: str | None = None,
) -> tuple[dict, PriceStats | None]:
    summary: dict = {
        "item_id": item_id,
        "name": name or (item.name if item else f"Item {item_id}"),
        "icon": item.icon if item else "",
        "quality": item.quality if item else None,
        "umbral_url": umbral_item_url(item_id),
        "scan_ts": None,
        "min_buyout": None,
        "min_buyout_formatted": None,
        "median_30d": None,
        "median_30d_formatted": None,
        "mean_30d": None,
        "std_dev": None,
        "z_score": None,
        "discount_pct": None,
        "sample_count": 0,
        "quantity": None,
        "sold_per_day": None,
        "liquidity_score": 0.0,
        "liquidity_tier": "low",
    }
    if snap is None or snap.min_buyout <= 0:
        return summary, None

    stats = compute_price_stats(snap.min_buyout, historical_medians(db, house_id, item_id, snap.ts))
    liq = compute_liquidity_score(
        snap.sold_per_day,
        snap.quantity,
        std_dev=stats.std_dev,
        mean_price=stats.mean,
    )
    summary.update(
        {
            "scan_ts": snap.ts,
            "min_buyout": snap.min_buyout,
            "min_buyout_formatted": format_copper(snap.min_buyout),
            "median_30d": stats.median,
            "median_30d_formatted": format_copper(stats.median),
            "mean_30d": stats.mean,
            "std_dev": stats.std_dev,
            "z_score": stats.z_score,
            "discount_pct": stats.discount_pct,
            "sample_count": stats.sample_count,
            "quantity": snap.quantity,
            "sold_per_day": snap.sold_per_day,
            "liquidity_score": liq.score,
            "liquidity_tier": liq.tier,
        }
    )
    return summary, stats


def get_item_summary(db: Session, item_id: int, house_id: int | None = None) -> dict | None:
    house_id = house_id or settings.house_id
    item = db.get(Item, item_id)
    snap = _latest_item_snapshot(db, house_id, item_id)
    if item is None and snap is None:
        return None
    return build_market_summary(db, house_id, item_id, snap, item=item)


def search_items(
    db: Session,
    q: str = "",
    limit: int = 10,
    house_id: int | None = None,
    category: str | None = None,
    profession: str | None = None,
    profession_role: Literal["all", "output", "reagent"] = "all",
    quality: int | None = None,
) -> list[dict]:
    """Case-insensitive item search & catalog browser with category/profession filters."""
    house_id = house_id or settings.house_id
    q = q.strip()
    if not q and not category and not profession and quality is None:
        return []

    stmt = select(Item)
    order_cols: list = []

    if q:
        lowered = q.lower()
        name_col = func.lower(Item.name)
        text_filters = [name_col.like(f"%{lowered}%")]
        if q.isdigit():
            text_filters.append(Item.item_id == int(q))
        stmt = stmt.where(or_(*text_filters))
        rank = case(
            (Item.item_id == (int(q) if q.isdigit() else -1), 0),
            (name_col == lowered, 1),
            (name_col.like(f"{lowered}%"), 2),
            (name_col.like(f"% {lowered}%"), 3),
            else_=4,
        )
        order_cols.extend([rank, func.length(Item.name), Item.name])
    else:
        order_cols.append(Item.name)

    if category:
        pred = category_predicate(Item, category)
        if pred is None:
            return []
        stmt = stmt.where(pred)

    if profession:
        prof_ids = profession_item_ids(db, profession, role=profession_role)
        if not prof_ids:
            return []
        stmt = stmt.where(Item.item_id.in_(prof_ids))

    if quality is not None:
        stmt = stmt.where(Item.quality == quality)

    items = db.scalars(stmt.order_by(*order_cols).limit(limit)).all()
    item_ids = [i.item_id for i in items]

    prices = latest_prices_map(db, house_id, item_ids)
    watched = set(
        db.scalars(
            select(WatchlistItem.item_id).where(WatchlistItem.item_id.in_(item_ids))
        ).all()
    )
    prof_map = item_professions_map(db, item_ids)

    results = []
    for item in items:
        snap = prices.get(item.item_id)
        liq = (
            compute_liquidity_score(snap.sold_per_day, snap.quantity)
            if snap and snap.min_buyout > 0
            else None
        )
        results.append(
            {
                "item_id": item.item_id,
                "name": item.name,
                "icon": item.icon,
                "quality": item.quality,
                "category_label": category_label_for_item(item.item_class, item.item_subclass),
                "professions": prof_map.get(item.item_id, []),
                "umbral_url": umbral_item_url(item.item_id),
                "min_buyout": snap.min_buyout if snap else None,
                "min_buyout_formatted": format_copper(snap.min_buyout) if snap else None,
                "quantity": snap.quantity if snap else None,
                "liquidity_score": liq.score if liq else 0.0,
                "liquidity_tier": liq.tier if liq else "low",
                "is_watched": item.item_id in watched,
            }
        )
    return results


def resolve_item(db: Session, query: str) -> Item | None:
    """Resolve a user-supplied item id or name to a catalog Item (best match)."""
    query = query.strip()
    if not query:
        return None
    if query.isdigit():
        item = db.get(Item, int(query))
        if item:
            return item
    matches = search_items(db, query, limit=1)
    return db.get(Item, matches[0]["item_id"]) if matches else None


def list_sniper_opportunities(
    db: Session,
    house_id: int | None = None,
    min_liquidity: float | None = None,
    sort_by: Literal["discount", "confidence"] = "discount",
) -> list[dict]:
    house_id = house_id or settings.house_id
    watchlist = db.scalars(select(WatchlistItem).where(WatchlistItem.enabled.is_(True))).all()
    ids = [w.item_id for w in watchlist]
    latest = latest_prices_map(db, house_id, ids)
    items_meta = {i.item_id: i for i in db.scalars(select(Item).where(Item.item_id.in_(ids))).all()}

    opportunities = []
    for watch in watchlist:
        snap = latest.get(watch.item_id)
        if not snap or snap.min_buyout <= 0:
            continue
        summary, stats = market_summary_and_stats(
            db, house_id, watch.item_id, snap, item=items_meta.get(watch.item_id), name=watch.name
        )
        if min_liquidity is not None and summary["liquidity_score"] < min_liquidity:
            continue
        summary["category"] = watch.category
        summary["is_deal"] = stats is not None and should_trigger_sniper(
            stats,
            z_threshold=watch.z_threshold,
            discount_pct_threshold=watch.discount_pct_threshold,
        )
        opportunities.append(summary)

    if sort_by == "confidence":
        opportunities.sort(
            key=lambda x: ((x["discount_pct"] or 0.0) * (0.5 + x["liquidity_score"] / 100.0)),
            reverse=True,
        )
    else:
        opportunities.sort(key=lambda x: x["discount_pct"] or 0.0, reverse=True)
    return opportunities


def list_craft_arbitrage(
    db: Session,
    profession: str | None = None,
    limit: int = 25,
    house_id: int | None = None,
    min_liquidity: float | None = None,
    sort_by: Literal["profit", "roi", "confidence"] = "profit",
) -> list[dict]:
    house_id = house_id or settings.house_id
    latest = latest_prices_map(db, house_id)
    price_lookup = {item_id: s.min_buyout for item_id, s in latest.items() if s.min_buyout > 0}
    item_names = {
        i.item_id: i.name for i in db.scalars(select(Item)).all()
    }

    all_recipes = db.scalars(select(Recipe)).all()
    recipes_by_product: dict[int, list[CraftRecipeSpec]] = {}
    for rec in all_recipes:
        if not rec.product_item_id:
            continue
        spec = CraftRecipeSpec(
            recipe_id=rec.recipe_id,
            recipe_name=rec.name,
            profession=rec.profession,
            product_item_id=rec.product_item_id,
            product_qty=rec.product_qty,
            reagents=rec.reagents,
        )
        recipes_by_product.setdefault(rec.product_item_id, []).append(spec)

    results = []
    for rec in all_recipes:
        if not rec.product_item_id:
            continue
        if profession and rec.profession != profession:
            continue
        spec = CraftRecipeSpec(
            recipe_id=rec.recipe_id,
            recipe_name=rec.name,
            profession=rec.profession,
            product_item_id=rec.product_item_id,
            product_qty=rec.product_qty,
            reagents=rec.reagents,
        )
        arb = resolve_craft_dag(
            spec,
            recipes_by_product=recipes_by_product,
            price_lookup=price_lookup,
            item_names=item_names,
            ah_cut_rate=settings.ah_cut_rate,
        )
        if arb is None:
            continue
        product_snap = latest.get(arb.product_item_id)
        if product_snap and product_snap.min_buyout > 0:
            prod_stats = compute_price_stats(
                product_snap.min_buyout,
                historical_medians(db, house_id, arb.product_item_id, product_snap.ts),
            )
            liq = compute_liquidity_score(
                product_snap.sold_per_day,
                product_snap.quantity,
                std_dev=prod_stats.std_dev,
                mean_price=prod_stats.mean,
            )
        else:
            liq = compute_liquidity_score(None, None)
        if min_liquidity is not None and liq.score < min_liquidity:
            continue
        results.append(
            {
                "recipe_id": arb.recipe_id,
                "name": arb.recipe_name,
                "profession": arb.profession,
                "product_item_id": arb.product_item_id,
                "umbral_url": umbral_item_url(arb.product_item_id),
                "product_qty": arb.product_qty,
                "reagent_cost": arb.optimal_reagent_cost_copper,
                "reagent_cost_formatted": format_copper(arb.optimal_reagent_cost_copper),
                "direct_reagent_cost": arb.direct_reagent_cost_copper,
                "direct_reagent_cost_formatted": format_copper(arb.direct_reagent_cost_copper),
                "savings_vs_direct": arb.savings_vs_direct_copper,
                "savings_vs_direct_formatted": format_copper(arb.savings_vs_direct_copper),
                "net_revenue": arb.net_revenue_copper,
                "net_revenue_formatted": format_copper(arb.net_revenue_copper),
                "net_profit": arb.net_profit_copper,
                "net_profit_formatted": format_copper(arb.net_profit_copper),
                "roi_pct": arb.roi_pct,
                "sold_per_day": product_snap.sold_per_day if product_snap else None,
                "liquidity_score": liq.score,
                "liquidity_tier": liq.tier,
                "craft_steps": [s.to_dict() for s in arb.steps],
            }
        )

    if sort_by == "roi":
        results.sort(key=lambda r: r["roi_pct"], reverse=True)
    elif sort_by == "confidence":
        results.sort(
            key=lambda r: r["net_profit"] * (0.5 + r["liquidity_score"] / 100.0),
            reverse=True,
        )
    else:
        results.sort(key=lambda r: r["net_profit"], reverse=True)
    return results[:limit]


def list_fishing_zones(db: Session, house_id: int | None = None) -> list[dict]:
    house_id = house_id or settings.house_id
    drop_ids = [d["item_id"] for z in FISHING_ZONES for d in z["drops"]]
    latest = latest_prices_map(db, house_id, drop_ids)

    zones_out = []
    for zone in FISHING_ZONES:
        gross_copper_hr = 0.0
        drops_out = []
        for drop in zone["drops"]:
            snap = latest.get(drop["item_id"])
            unit_price = snap.min_buyout if snap else 0
            ev_copper = unit_price * drop["expected_per_hour"]
            gross_copper_hr += ev_copper
            drops_out.append(
                {
                    "item_id": drop["item_id"],
                    "name": drop["name"],
                    "umbral_url": umbral_item_url(drop["item_id"]),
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
    return zones_out


def get_item_seasonality(
    db: Session,
    item_id: int,
    days: int = 30,
    house_id: int | None = None,
    tz_name: str = "UTC",
) -> dict | None:
    house_id = house_id or settings.house_id

    def _load_snaps(granularity: str) -> list[PriceSnapshot]:
        q = select(PriceSnapshot).where(
            PriceSnapshot.house_id == house_id,
            PriceSnapshot.item_id == item_id,
            PriceSnapshot.granularity == granularity,
        )
        newest = db.scalar(q.order_by(PriceSnapshot.ts.desc()).limit(1))
        if newest is None:
            return []
        cutoff = newest.ts - days * 86_400
        return list(db.scalars(q.where(PriceSnapshot.ts >= cutoff).order_by(PriceSnapshot.ts)).all())

    hourly_snaps = _load_snaps("1h")
    hourly_result = compute_seasonality(
        [(s.ts, s.min_buyout, s.quantity) for s in hourly_snaps],
        tz_name=tz_name,
    )
    hourly_slots = hourly_result["distinct_slots"]

    granularity = "1h"
    result = hourly_result

    # If hourly coverage is still sparse (< 2 days or < 12 slots), prefer daily snapshots
    # when they provide broader day-of-week coverage. Daily rollups are keyed in UTC.
    if hourly_result["distinct_days"] < 2 or hourly_slots < 12:
        daily_snaps = _load_snaps("1d")
        if daily_snaps:
            daily_result = compute_seasonality(
                [(s.ts, s.min_buyout, s.quantity) for s in daily_snaps],
                tz_name="UTC",
            )
            if hourly_result["sample_count"] == 0 or daily_result["distinct_days"] > hourly_result["distinct_days"]:
                granularity = "1d"
                result = daily_result

    if result["sample_count"] == 0:
        return None

    item = db.get(Item, item_id)
    return {
        "item_id": item_id,
        "name": item.name if item else f"Item {item_id}",
        "days": days,
        "granularity": granularity,
        "hourly_slots_collected": hourly_slots,
        "umbral_url": umbral_item_url(item_id),
        **result,
    }
