import math
import statistics
from dataclasses import dataclass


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
