from app.services.analytics import (
    compute_craft_arbitrage,
    compute_price_stats,
    format_copper,
    should_trigger_sniper,
)
from app.services.discord import build_sniper_embed


def test_format_copper() -> None:
    assert format_copper(10900) == "1g 09s 00c"
    assert format_copper(420) == "4s 20c"
    assert format_copper(66) == "66c"
    assert format_copper(-150) == "-1s 50c"


def test_compute_price_stats_and_sniper_trigger() -> None:
    history = [10000, 10200, 9800, 10100, 9900, 10050, 9950]
    # Big dip to 6000 copper (~40% below median)
    stats = compute_price_stats(current_price=6000, historical_prices=history)
    assert stats.sample_count == 7
    assert stats.median == 10000.0
    assert stats.discount_pct == 40.0
    assert stats.z_score < -1.5
    assert should_trigger_sniper(stats, z_threshold=1.5, discount_pct_threshold=20.0) is True

    # Normal price at 9950 copper should not trigger
    normal_stats = compute_price_stats(current_price=9950, historical_prices=history)
    assert should_trigger_sniper(normal_stats, z_threshold=1.5, discount_pct_threshold=20.0) is False


def test_compute_craft_arbitrage_with_ah_cut() -> None:
    # Recipe: 2x Stonescale Eel (150c each = 300c) -> 1x Stonescale Oil (500c)
    # Gross = 500c, 5% AH cut => Net = 475c, Profit = +175c (58.33% ROI)
    prices = {13422: 150, 13423: 500}
    arb = compute_craft_arbitrage(
        recipe_id=1,
        recipe_name="Stonescale Oil",
        profession="alchemy",
        product_item_id=13423,
        product_qty=1,
        reagents=[[13422, 2]],
        price_lookup=prices,
        ah_cut_rate=0.05,
    )
    assert arb is not None
    assert arb.reagent_cost_copper == 300
    assert arb.net_revenue_copper == 475
    assert arb.net_profit_copper == 175
    assert arb.roi_pct == 58.33


def test_discord_embed_has_umbral_attribution() -> None:
    stats = compute_price_stats(6000, [10000, 10100, 9900])
    embed = build_sniper_embed(
        item_id=13926,
        item_name="Golden Pearl",
        icon="inv_misc_orb_03",
        min_buyout=6000,
        quantity=5,
        stats=stats,
    )
    assert embed["url"] == "https://umbralmarket.com/forever/item/13926"
    assert "Data by Umbral Market" in embed["footer"]["text"]
