from app.services.analytics import (
    CraftRecipeSpec,
    compute_craft_arbitrage,
    compute_liquidity_score,
    compute_price_stats,
    compute_seasonality,
    format_copper,
    resolve_craft_dag,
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


def test_compute_liquidity_score_tiers() -> None:
    high = compute_liquidity_score(sold_per_day=25.0, quantity=60, std_dev=50.0, mean_price=1000.0)
    assert high.tier == "high"
    assert high.score >= 85.0

    med = compute_liquidity_score(sold_per_day=3.0, quantity=8, std_dev=150.0, mean_price=1000.0)
    assert med.tier == "medium"
    assert 35.0 <= med.score < 65.0

    low = compute_liquidity_score(sold_per_day=0.0, quantity=1, std_dev=900.0, mean_price=1000.0)
    assert low.tier == "low"
    assert low.score < 35.0


def test_resolve_craft_dag_prefers_crafting_cheaper_intermediate() -> None:
    # Eel (100c) -> Oil (buy 500c, or craft from 2x Eel = 200c) -> Flask (sells 800c)
    oil = CraftRecipeSpec(
        recipe_id=10,
        recipe_name="Stonescale Oil",
        profession="alchemy",
        product_item_id=13423,
        product_qty=1,
        reagents=[[13422, 2]],
    )
    flask = CraftRecipeSpec(
        recipe_id=11,
        recipe_name="Flask of Titans",
        profession="alchemy",
        product_item_id=13510,
        product_qty=1,
        reagents=[[13423, 1]],
    )
    prices = {13422: 100, 13423: 500, 13510: 800}
    res = resolve_craft_dag(
        flask,
        recipes_by_product={13423: [oil], 13510: [flask]},
        price_lookup=prices,
        item_names={13422: "Stonescale Eel", 13423: "Stonescale Oil", 13510: "Flask of Titans"},
        ah_cut_rate=0.05,
    )
    assert res is not None
    assert res.direct_reagent_cost_copper == 500
    assert res.optimal_reagent_cost_copper == 200
    assert res.savings_vs_direct_copper == 300
    assert res.net_revenue_copper == 760
    assert res.net_profit_copper == 560
    assert res.steps[0].action == "craft"
    assert res.steps[0].children[0].action == "buy"


def test_resolve_craft_dag_handles_cycles() -> None:
    # Cycle A -> B -> A should not infinite loop; falls back to buy price
    rec_a = CraftRecipeSpec(1, "Craft A", "alchemy", 100, 1, [[200, 1]])
    rec_b = CraftRecipeSpec(2, "Craft B", "alchemy", 200, 1, [[100, 1]])
    res = resolve_craft_dag(
        rec_a,
        recipes_by_product={100: [rec_a], 200: [rec_b]},
        price_lookup={100: 500, 200: 150},
    )
    assert res is not None
    assert res.optimal_reagent_cost_copper == 150
    assert res.steps[0].action == "buy"


def test_resolve_craft_dag_uses_whole_batch_arithmetic() -> None:
    # Intermediate recipe yields 3x Oil for 300c; target needs 1x Oil,
    # so crafting requires 1 full batch (300c), not 100c.
    # Buying 1x Oil costs 250c, so DAG should choose "buy" (250c < 300c).
    oil = CraftRecipeSpec(10, "Stonescale Oil", "alchemy", 13423, 3, [[13422, 3]])
    flask = CraftRecipeSpec(11, "Flask", "alchemy", 13510, 1, [[13423, 1]])
    res = resolve_craft_dag(
        flask,
        recipes_by_product={13423: [oil], 13510: [flask]},
        price_lookup={13422: 100, 13423: 250, 13510: 500},
    )
    assert res is not None
    assert res.optimal_reagent_cost_copper == 250
    assert res.steps[0].action == "buy"


def test_compute_seasonality_aggregates_by_day_and_hour() -> None:
    from datetime import UTC, datetime

    t_dip = int(datetime(2026, 12, 7, 4, 0, tzinfo=UTC).timestamp())   # Mon 04:00 UTC
    t_peak = int(datetime(2026, 12, 9, 20, 0, tzinfo=UTC).timestamp())  # Wed 20:00 UTC
    res = compute_seasonality([(t_dip, 5000, 30), (t_peak, 15000, 10)])
    assert res["sample_count"] == 2
    assert res["overall_mean_copper"] == 10000
    assert res["best_buy_window"]["day_name"] == "Mon"
    assert res["best_buy_window"]["hour_of_day"] == 4
    assert res["best_sell_window"]["day_name"] == "Wed"
    assert res["best_sell_window"]["hour_of_day"] == 20
    assert res["is_flat"] is False
    assert res["distinct_slots"] == 2
    assert res["distinct_days"] == 2
    assert compute_seasonality([])["cells"] == []


def test_compute_seasonality_marks_flat_prices() -> None:
    from datetime import UTC, datetime

    t1 = int(datetime(2026, 12, 7, 4, 0, tzinfo=UTC).timestamp())
    t2 = int(datetime(2026, 12, 8, 4, 0, tzinfo=UTC).timestamp())
    res = compute_seasonality([(t1, 5000, 10), (t2, 5000, 12)])
    assert res["is_flat"] is True
    assert res["best_buy_window"] is None
    assert res["best_sell_window"] is None
