import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo


def format_copper(copper: float) -> str:
    """Format copper into human-readable WoW gold/silver/copper string."""
    total = round(abs(copper))
    sign = "-" if copper < 0 else ""
    gold = total // 10_000
    silver = (total % 10_000) // 100
    c = total % 100
    if gold > 0:
        return f"{sign}{gold}g {silver:02d}s {c:02d}c"
    if silver > 0:
        return f"{sign}{silver}s {c:02d}c"
    return f"{sign}{c}c"


@dataclass(frozen=True)
class PriceStats:
    sample_count: int
    mean: float
    median: float
    std_dev: float
    z_score: float
    discount_pct: float


def compute_price_stats(current_price: int, historical_prices: list[int]) -> PriceStats:
    """
    Compute rolling mean, median, sample std_dev, Z-score, and % discount vs median.
    Negative Z-score means current_price is below the historical mean.
    Positive discount_pct means current_price is cheaper than historical median.
    """
    valid = [p for p in historical_prices if p > 0]
    if not valid:
        return PriceStats(
            sample_count=0,
            mean=float(current_price),
            median=float(current_price),
            std_dev=0.0,
            z_score=0.0,
            discount_pct=0.0,
        )

    mean_val = statistics.mean(valid)
    median_val = statistics.median(valid)
    std_val = statistics.stdev(valid) if len(valid) >= 2 else 0.0

    if std_val > 0:
        z_score = (current_price - mean_val) / std_val
    else:
        z_score = 0.0

    discount_pct = ((median_val - current_price) / median_val) * 100.0 if median_val > 0 else 0.0

    return PriceStats(
        sample_count=len(valid),
        mean=round(mean_val, 2),
        median=round(median_val, 2),
        std_dev=round(std_val, 2),
        z_score=round(z_score, 3),
        discount_pct=round(discount_pct, 2),
    )


def should_trigger_sniper(
    stats: PriceStats,
    z_threshold: float,
    discount_pct_threshold: float,
    min_samples: int = 3,
) -> bool:
    """Return True if an item qualifies as a sniper deal."""
    if stats.sample_count < min_samples:
        return False
    if stats.discount_pct <= 0:
        return False
    z_hit = stats.std_dev > 0 and stats.z_score <= -abs(z_threshold)
    discount_hit = stats.discount_pct >= discount_pct_threshold
    return z_hit or discount_hit


@dataclass(frozen=True)
class LiquidityScore:
    score: float
    tier: Literal["high", "medium", "low"]


def compute_liquidity_score(
    sold_per_day: float | None,
    quantity: int | None,
    std_dev: float = 0.0,
    mean_price: float = 0.0,
) -> LiquidityScore:
    """
    Score item liquidity & price confidence on a 0-100 scale.
    Combines daily sales velocity (0-50), AH depth (0-30), and price stability (0-20).
    """
    sold = max(0.0, float(sold_per_day or 0.0))
    qty = max(0, int(quantity or 0))

    volume_pts = min(50.0, (math.log1p(sold) / math.log1p(20.0)) * 50.0)
    depth_pts = min(30.0, (math.log1p(qty) / math.log1p(50.0)) * 30.0)

    if mean_price > 0 and std_dev >= 0:
        cv = std_dev / mean_price
        stability_pts = max(0.0, 20.0 * (1.0 - min(cv, 1.0)))
    else:
        stability_pts = 10.0

    score = round(min(100.0, max(0.0, volume_pts + depth_pts + stability_pts)), 1)
    if score >= 65.0:
        tier: Literal["high", "medium", "low"] = "high"
    elif score >= 35.0:
        tier = "medium"
    else:
        tier = "low"
    return LiquidityScore(score=score, tier=tier)


@dataclass(frozen=True)
class ArbitrageResult:
    recipe_id: int
    recipe_name: str
    profession: str
    product_item_id: int
    product_qty: int
    reagent_cost_copper: int
    gross_revenue_copper: int
    net_revenue_copper: int
    net_profit_copper: int
    roi_pct: float


def compute_craft_arbitrage(
    recipe_id: int,
    recipe_name: str,
    profession: str,
    product_item_id: int,
    product_qty: int,
    reagents: list[list[int]],
    price_lookup: dict[int, int],
    ah_cut_rate: float = 0.05,
) -> ArbitrageResult | None:
    """
    Calculate Cook/Alchemy vs. Raw crafting arbitrage after the 5% AH cut.
    Returns None if any reagent or product has no live AH price.
    """
    product_price = price_lookup.get(product_item_id)
    if not product_price or product_price <= 0 or not reagents:
        return None

    reagent_cost = 0
    for reagent_id, qty in reagents:
        unit_price = price_lookup.get(reagent_id)
        if not unit_price or unit_price <= 0:
            return None
        reagent_cost += unit_price * qty

    gross_revenue = product_price * product_qty
    net_revenue = math.floor(gross_revenue * (1.0 - ah_cut_rate))
    net_profit = net_revenue - reagent_cost
    roi_pct = (net_profit / reagent_cost) * 100.0 if reagent_cost > 0 else 0.0

    return ArbitrageResult(
        recipe_id=recipe_id,
        recipe_name=recipe_name,
        profession=profession,
        product_item_id=product_item_id,
        product_qty=product_qty,
        reagent_cost_copper=reagent_cost,
        gross_revenue_copper=gross_revenue,
        net_revenue_copper=net_revenue,
        net_profit_copper=net_profit,
        roi_pct=round(roi_pct, 2),
    )


@dataclass(frozen=True)
class CraftRecipeSpec:
    recipe_id: int
    recipe_name: str
    profession: str
    product_item_id: int
    product_qty: int
    reagents: list[list[int]]


@dataclass
class CraftStep:
    item_id: int
    item_name: str
    qty: int
    action: Literal["buy", "craft"]
    unit_cost_copper: int
    total_cost_copper: int
    recipe_id: int | None = None
    recipe_name: str | None = None
    profession: str | None = None
    children: list["CraftStep"] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "item_name": self.item_name,
            "qty": self.qty,
            "action": self.action,
            "unit_cost": self.unit_cost_copper,
            "unit_cost_formatted": format_copper(self.unit_cost_copper),
            "total_cost": self.total_cost_copper,
            "total_cost_formatted": format_copper(self.total_cost_copper),
            "recipe_id": self.recipe_id,
            "recipe_name": self.recipe_name,
            "profession": self.profession,
            "children": [c.to_dict() for c in self.children],
        }


@dataclass(frozen=True)
class DagArbitrageResult:
    recipe_id: int
    recipe_name: str
    profession: str
    product_item_id: int
    product_qty: int
    direct_reagent_cost_copper: int
    optimal_reagent_cost_copper: int
    savings_vs_direct_copper: int
    gross_revenue_copper: int
    net_revenue_copper: int
    net_profit_copper: int
    roi_pct: float
    steps: list[CraftStep]


def _resolve_reagent_node(
    item_id: int,
    qty: int,
    recipes_by_product: dict[int, list[CraftRecipeSpec]],
    price_lookup: dict[int, int],
    item_names: dict[int, str],
    visited: frozenset[int],
    depth: int,
    max_depth: int,
) -> CraftStep | None:
    buy_unit = price_lookup.get(item_id)
    buy_total = buy_unit * qty if buy_unit and buy_unit > 0 else None
    name = item_names.get(item_id, f"Item {item_id}")

    best_craft: CraftStep | None = None
    if depth < max_depth and item_id not in visited:
        next_visited = visited | {item_id}
        for sub in recipes_by_product.get(item_id, []):
            if not sub.reagents or sub.product_qty <= 0:
                continue
            batches = math.ceil(qty / sub.product_qty)
            sub_children: list[CraftStep] = []
            sub_batch_cost = 0
            possible = True
            for sub_r_id, sub_r_qty in sub.reagents:
                child = _resolve_reagent_node(
                    sub_r_id,
                    sub_r_qty * batches,
                    recipes_by_product,
                    price_lookup,
                    item_names,
                    next_visited,
                    depth + 1,
                    max_depth,
                )
                if child is None:
                    possible = False
                    break
                sub_children.append(child)
                sub_batch_cost += child.total_cost_copper
            if not possible:
                continue
            unit_cost = round(sub_batch_cost / qty)
            if best_craft is None or sub_batch_cost < best_craft.total_cost_copper:
                best_craft = CraftStep(
                    item_id=item_id,
                    item_name=name,
                    qty=qty,
                    action="craft",
                    unit_cost_copper=unit_cost,
                    total_cost_copper=sub_batch_cost,
                    recipe_id=sub.recipe_id,
                    recipe_name=sub.recipe_name,
                    profession=sub.profession,
                    children=sub_children,
                )

    if best_craft is not None and (buy_total is None or best_craft.total_cost_copper < buy_total):
        return best_craft
    if buy_total is not None and buy_unit is not None:
        return CraftStep(
            item_id=item_id,
            item_name=name,
            qty=qty,
            action="buy",
            unit_cost_copper=buy_unit,
            total_cost_copper=buy_total,
        )
    return None


def resolve_craft_dag(
    recipe: CraftRecipeSpec,
    recipes_by_product: dict[int, list[CraftRecipeSpec]],
    price_lookup: dict[int, int],
    item_names: dict[int, str] | None = None,
    ah_cut_rate: float = 0.05,
    max_depth: int = 4,
) -> DagArbitrageResult | None:
    """
    Resolve multi-step crafting arbitrage (make vs. buy intermediate reagents).
    Returns None if the product has no live price or any reagent path is unpriced.
    """
    product_price = price_lookup.get(recipe.product_item_id)
    if not product_price or product_price <= 0 or not recipe.reagents:
        return None

    names = item_names or {}
    visited = frozenset({recipe.product_item_id})

    steps: list[CraftStep] = []
    direct_cost = 0
    direct_complete = True
    optimal_cost = 0

    for reagent_id, qty in recipe.reagents:
        unit_price = price_lookup.get(reagent_id)
        if unit_price and unit_price > 0:
            direct_cost += unit_price * qty
        else:
            direct_complete = False

        step = _resolve_reagent_node(
            reagent_id,
            qty,
            recipes_by_product,
            price_lookup,
            names,
            visited,
            depth=1,
            max_depth=max_depth,
        )
        if step is None:
            return None
        steps.append(step)
        optimal_cost += step.total_cost_copper

    if not direct_complete:
        direct_cost = optimal_cost

    gross_revenue = product_price * recipe.product_qty
    net_revenue = math.floor(gross_revenue * (1.0 - ah_cut_rate))
    net_profit = net_revenue - optimal_cost
    roi_pct = (net_profit / optimal_cost) * 100.0 if optimal_cost > 0 else 0.0

    return DagArbitrageResult(
        recipe_id=recipe.recipe_id,
        recipe_name=recipe.recipe_name,
        profession=recipe.profession,
        product_item_id=recipe.product_item_id,
        product_qty=recipe.product_qty,
        direct_reagent_cost_copper=direct_cost,
        optimal_reagent_cost_copper=optimal_cost,
        savings_vs_direct_copper=direct_cost - optimal_cost,
        gross_revenue_copper=gross_revenue,
        net_revenue_copper=net_revenue,
        net_profit_copper=net_profit,
        roi_pct=round(roi_pct, 2),
        steps=steps,
    )


# Level 30-50 Rogue-friendly fishing zones with approximate catch rates per hour (~140 casts/hr)
FISHING_ZONES = [
    {
        "zone": "Tanaris (Steamwheedle / Coast)",
        "level_range": "40-50",
        "casts_per_hour": 140,
        "notes": "Oily Blackmouth & Firefin Snapper pools + Mithril-Bound Trunks (Golden Pearl / Fadeleaf chance).",
        "drops": [
            {"item_id": 13422, "name": "Stonescale Eel", "expected_per_hour": 18.0},
            {"item_id": 6359, "name": "Firefin Snapper", "expected_per_hour": 28.0},
            {"item_id": 6358, "name": "Oily Blackmouth", "expected_per_hour": 14.0},
            {"item_id": 13926, "name": "Golden Pearl", "expected_per_hour": 0.4},
        ],
    },
    {
        "zone": "Feralas (Forgotten Coast / Isle of Dread)",
        "level_range": "40-50",
        "casts_per_hour": 140,
        "notes": "High Stonescale Eel density + Big-mouth Clams for Golden Pearls.",
        "drops": [
            {"item_id": 13422, "name": "Stonescale Eel", "expected_per_hour": 24.0},
            {"item_id": 6358, "name": "Oily Blackmouth", "expected_per_hour": 20.0},
            {"item_id": 4655, "name": "Giant Clam Meat", "expected_per_hour": 10.0},
            {"item_id": 13926, "name": "Golden Pearl", "expected_per_hour": 0.45},
        ],
    },
    {
        "zone": "Stranglethorn Vale (Coast / Pools)",
        "level_range": "30-45",
        "casts_per_hour": 140,
        "notes": "Consistent Firefin Snapper & Oily Blackmouth pools with trunk spawns.",
        "drops": [
            {"item_id": 6358, "name": "Oily Blackmouth", "expected_per_hour": 30.0},
            {"item_id": 6359, "name": "Firefin Snapper", "expected_per_hour": 26.0},
            {"item_id": 7974, "name": "Zesty Clam Meat", "expected_per_hour": 14.0},
        ],
    },
    {
        "zone": "The Barrens (Wailing Caverns / Oasis)",
        "level_range": "15-30 (Rogue Stealth / Quick)",
        "casts_per_hour": 140,
        "notes": "Deviate Fish for Savory Deviate Delight (always high liquidity on PvP realms).",
        "drops": [
            {"item_id": 6522, "name": "Deviate Fish", "expected_per_hour": 42.0},
            {"item_id": 6358, "name": "Oily Blackmouth", "expected_per_hour": 8.0},
        ],
    },
]

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def compute_seasonality(snapshots: list[tuple[int, int, int]], tz_name: str = "UTC") -> dict:
    """
    Aggregate (ts, min_buyout, quantity) snapshots into a 7x24 day-of-week x hour-of-day matrix.
    Converts each UTC timestamp using the given IANA timezone (handling DST & fractional offsets).
    """
    tz_info = UTC if tz_name.upper() == "UTC" else ZoneInfo(tz_name)
    valid = [(ts, p, q) for ts, p, q in snapshots if p > 0]
    if not valid:
        return {
            "sample_count": 0,
            "overall_mean_copper": 0,
            "overall_mean_formatted": "0c",
            "best_buy_window": None,
            "best_sell_window": None,
            "is_flat": False,
            "distinct_slots": 0,
            "distinct_days": 0,
            "timezone": tz_name,
            "cells": [],
        }

    overall_mean = statistics.mean(p for _, p, _ in valid)
    buckets: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    for ts, price, qty in valid:
        dt = datetime.fromtimestamp(ts, tz=UTC).astimezone(tz_info)
        buckets[(dt.weekday(), dt.hour)].append((price, qty))

    cells = []
    for (dow, hour), entries in sorted(buckets.items()):
        avg_price = round(statistics.mean(p for p, _ in entries))
        avg_qty = round(statistics.mean(q for _, q in entries), 1)
        rel_pct = round(((avg_price - overall_mean) / overall_mean) * 100.0, 2) if overall_mean > 0 else 0.0
        cells.append(
            {
                "day_of_week": dow,
                "day_name": DAY_NAMES[dow],
                "hour_of_day": hour,
                "avg_price_copper": avg_price,
                "avg_price_formatted": format_copper(avg_price),
                "avg_quantity": avg_qty,
                "sample_count": len(entries),
                "relative_pct": rel_pct,
            }
        )

    best_buy = min(cells, key=lambda c: c["avg_price_copper"])
    best_sell = max(cells, key=lambda c: c["avg_price_copper"])
    is_flat = best_buy["avg_price_copper"] == best_sell["avg_price_copper"]

    return {
        "sample_count": len(valid),
        "overall_mean_copper": round(overall_mean),
        "overall_mean_formatted": format_copper(overall_mean),
        "best_buy_window": None if is_flat else best_buy,
        "best_sell_window": None if is_flat else best_sell,
        "is_flat": is_flat,
        "distinct_slots": len(cells),
        "distinct_days": len({c["day_of_week"] for c in cells}),
        "timezone": tz_name,
        "cells": cells,
    }
