from app.config import settings
from app.models import Item, PriceSnapshot
from app.services.backtest import run_backtest


def test_backtest_mean_reversion_replays_profitably(db_session):
    db_session.add(Item(item_id=13926, name="Golden Pearl", quality=2))
    base_ts = 1_700_000_000
    # 6 baseline points around 10g (100,000c), then a sharp dip to 5g (50,000c), then recovery to 10g
    prices = [100_000, 102_000, 98_000, 100_000, 101_000, 99_000, 50_000, 100_000, 101_000]
    for i, p in enumerate(prices):
        db_session.add(
            PriceSnapshot(
                house_id=settings.house_id,
                item_id=13926,
                ts=base_ts + i * 3600,
                granularity="1h",
                min_buyout=p,
                market_value=p,
                median_price=p,
                quantity=20,
                sold_per_day=10.0,
            )
        )
    db_session.commit()

    res = run_backtest(
        db_session,
        house_id=settings.house_id,
        item_id=13926,
        days=30,
        max_z_score=-1.5,
        min_discount_pct=20.0,
        take_profit_vs_median_pct=95.0,
        max_hold_hours=72,
        initial_capital_copper=1_000_000,
        position_size_pct=50.0,
    )
    assert res["trade_count"] == 1
    assert res["win_rate_pct"] == 100.0
    assert res["total_return_copper"] > 0
    assert res["trades"][0]["exit_reason"] == "take_profit"
    assert len(res["equity_curve"]) == len(prices)


def test_backtest_api_endpoint(client):
    resp = client.post(
        "/api/backtest",
        json={"item_id": 13926, "days": 30, "max_z_score": -1.5, "min_discount_pct": 15.0},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["item_id"] == 13926
    assert "equity_curve" in body
    assert "trades" in body
