from datetime import UTC, datetime

from app.config import settings
from app.models import Item, PriceSnapshot
from app.services import ledger


def _seed_item_and_price(db, item_id: int = 13444, name: str = "Dreamfoil", min_buyout: int = 20000):
    db.add(Item(item_id=item_id, name=name, quality=1, item_class=7, item_subclass=9))
    db.add(
        PriceSnapshot(
            house_id=settings.house_id,
            item_id=item_id,
            ts=1700000000,
            granularity="1h",
            min_buyout=min_buyout,
            market_value=min_buyout,
            median_price=min_buyout,
            quantity=50,
            num_auctions=10,
        )
    )
    db.commit()


def test_fifo_realized_and_unrealized_pnl(db_session):
    _seed_item_and_price(db_session, item_id=13444, name="Dreamfoil", min_buyout=20_000)

    # Buy 10 @ 1g (10,000c) and 10 @ 1.5g (15,000c)
    ledger.create_trade(
        db_session,
        house_id=settings.house_id,
        item_id=13444,
        side="buy",
        quantity=10,
        unit_price_copper=10_000,
        executed_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC).replace(tzinfo=None),
    )
    ledger.create_trade(
        db_session,
        house_id=settings.house_id,
        item_id=13444,
        side="buy",
        quantity=10,
        unit_price_copper=15_000,
        executed_at=datetime(2026, 12, 2, 10, 0, tzinfo=UTC).replace(tzinfo=None),
    )
    # Sell 15 @ 2g (20,000c) -> gross 300,000c, 5% cut = 15,000c -> net = 285,000c
    # FIFO cost basis: 10*10,000 + 5*15,000 = 175,000c -> realized = 110,000c
    sell = ledger.create_trade(
        db_session,
        house_id=settings.house_id,
        item_id=13444,
        side="sell",
        quantity=15,
        unit_price_copper=20_000,
        executed_at=datetime(2026, 12, 3, 10, 0, tzinfo=UTC).replace(tzinfo=None),
    )
    assert sell.ah_cut_copper == 15_000

    summary = ledger.compute_ledger_summary(db_session, house_id=settings.house_id)
    assert summary["trade_count"] == 3
    assert summary["win_rate_pct"] == 100.0
    assert summary["total_realized_pnl_copper"] == 110_000
    # Remaining: 5 @ 15,000c = 75,000c cost basis; MTM @ 20,000c * 0.95 = 95,000c -> +20,000c
    assert summary["total_unrealized_pnl_copper"] == 20_000
    assert summary["open_positions_count"] == 1
    pos = summary["positions"][0]
    assert pos["open_qty"] == 5
    assert pos["avg_cost_copper"] == 15_000


def test_csv_and_tsm_import_dedup(db_session):
    _seed_item_and_price(db_session, item_id=13444, name="Dreamfoil", min_buyout=20_000)

    generic_csv = (
        "item_name,side,quantity,unit_price_copper,executed_at,notes\n"
        "Dreamfoil,buy,10,10000,2026-12-01T12:00:00,snipe\n"
        "Dreamfoil,sell,5,20000,2026-12-02T12:00:00,flip\n"
    )
    res1 = ledger.import_trades_csv(db_session, house_id=settings.house_id, csv_text=generic_csv)
    assert res1["imported"] == 2
    assert res1["skipped_duplicates"] == 0
    assert res1["errors"] == []

    # Re-importing the exact same CSV should deduplicate
    res2 = ledger.import_trades_csv(db_session, house_id=settings.house_id, csv_text=generic_csv)
    assert res2["imported"] == 0
    assert res2["skipped_duplicates"] == 2

    tsm_csv = (
        "itemString,itemName,type,quantity,price,time,source\n"
        "i:13444,Dreamfoil,Buy,4,11000,1700000100,Auction\n"
        "i:13444,Dreamfoil,Sale,4,22000,1700000200,Auction\n"
    )
    res3 = ledger.import_trades_csv(db_session, house_id=settings.house_id, csv_text=tsm_csv)
    assert res3["imported"] == 2
    assert res3["errors"] == []


def test_ledger_api_endpoints(client, db_session):
    _seed_item_and_price(db_session, item_id=13444, name="Dreamfoil", min_buyout=20_000)

    resp = client.post(
        "/api/ledger",
        json={
            "item_id": 13444,
            "side": "buy",
            "quantity": 10,
            "unit_price_copper": 10_000,
            "notes": "api test",
        },
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["item_name"] == "Dreamfoil"

    list_resp = client.get("/api/ledger")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    summary_resp = client.get("/api/ledger/summary")
    assert summary_resp.status_code == 200
    assert summary_resp.json()["open_positions_count"] == 1

    del_resp = client.delete(f"/api/ledger/{created['id']}")
    assert del_resp.status_code == 204
    assert client.get("/api/ledger").json() == []


def test_unmatched_sell_does_not_inflate_pnl_and_timestamps_validated(db_session):
    _seed_item_and_price(db_session, item_id=13444, name="Dreamfoil", min_buyout=20_000)

    # Sell 5 with no prior buy -> should not count as realized profit
    ledger.create_trade(
        db_session,
        house_id=settings.house_id,
        item_id=13444,
        side="sell",
        quantity=5,
        unit_price_copper=20_000,
    )
    summary = ledger.compute_ledger_summary(db_session, house_id=settings.house_id)
    assert summary["total_realized_pnl_copper"] == 0
    assert summary["sell_count"] == 0
    assert summary["unmatched_sold_qty"] == 5

    # Invalid timestamp should report a row error; missing timestamp should dedup stably
    bad_csv = "item_name,side,quantity,unit_price_copper,executed_at\nDreamfoil,buy,2,10000,not-a-date\n"
    bad_res = ledger.import_trades_csv(db_session, house_id=settings.house_id, csv_text=bad_csv)
    assert bad_res["imported"] == 0
    assert len(bad_res["errors"]) == 1

    no_ts_csv = "item_name,side,quantity,unit_price_copper\nDreamfoil,buy,2,10000\n"
    r1 = ledger.import_trades_csv(db_session, house_id=settings.house_id, csv_text=no_ts_csv)
    r2 = ledger.import_trades_csv(db_session, house_id=settings.house_id, csv_text=no_ts_csv)
    assert r1["imported"] == 1
    assert r2["imported"] == 0
    assert r2["skipped_duplicates"] == 1
