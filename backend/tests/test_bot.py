import pytest
from sqlalchemy.orm import Session

from app import bot, bot_embeds
from app.models import AlertLog
from app.services import market
from app.services import watchlist as watchlist_service


def test_lookup_price_by_name_and_id(seeded_db: Session) -> None:
    by_name = bot.lookup_price(seeded_db, "golden")
    assert by_name is not None and by_name["item_id"] == 13926
    assert bot.lookup_price(seeded_db, "13422")["name"] == "Stonescale Eel"
    assert bot.lookup_price(seeded_db, "does not exist") is None


def test_watch_item_creates_and_subscribes(seeded_db: Session) -> None:
    result = bot.watch_item(seeded_db, "Stonescale Eel", "111", z_threshold=2.5)
    assert result is not None
    assert result.created and result.subscribed
    watch = watchlist_service.get_watch(seeded_db, 13422, include_market=False)
    assert watch["z_threshold"] == 2.5
    assert watch["discount_pct_threshold"] == 20.0

    again = bot.watch_item(seeded_db, "13422", "111")
    assert not again.created and not again.subscribed
    # Thresholds are preserved when not supplied
    assert watchlist_service.get_watch(seeded_db, 13422, include_market=False)["z_threshold"] == 2.5


def test_watch_existing_keeps_category_and_reenables(seeded_db: Session) -> None:
    watchlist_service.update_watch(
        seeded_db, 13926, watchlist_service.WatchlistUpdate(enabled=False)
    )
    result = bot.watch_item(seeded_db, "golden pearl", "222")
    assert not result.created
    watch = watchlist_service.get_watch(seeded_db, 13926, include_market=False)
    assert watch["category"] == "pearl"
    assert watch["enabled"] is True


def test_unwatch_item(seeded_db: Session) -> None:
    bot.watch_item(seeded_db, "golden pearl", "333")
    name, was_subscribed, removed = bot.unwatch_item(seeded_db, "golden pearl", "333")
    assert (name, was_subscribed, removed) == ("Golden Pearl", True, False)
    assert watchlist_service.get_watch(seeded_db, 13926) is not None

    _, was_subscribed, removed = bot.unwatch_item(seeded_db, "golden pearl", "333", True)
    assert (was_subscribed, removed) == (False, True)
    assert watchlist_service.get_watch(seeded_db, 13926) is None
    assert bot.unwatch_item(seeded_db, "nope", "333") is None


def test_pending_alerts_include_subscribers(seeded_db: Session) -> None:
    assert bot.max_alert_id(seeded_db) == 0
    watchlist_service.subscribe_user(seeded_db, 13926, "444")
    seeded_db.add(
        AlertLog(
            house_id=110,
            item_id=13926,
            item_name="Golden Pearl",
            scan_ts=1,
            min_buyout=6000,
            baseline_median=10000,
            z_score=-3.2,
            discount_pct=40.0,
        )
    )
    seeded_db.commit()
    alerts = bot.pending_alerts(seeded_db, after_id=0)
    assert len(alerts) == 1
    assert alerts[0]["subscribers"] == ["444"]
    assert alerts[0]["icon"] == "inv_misc_orb_03"
    assert bot.pending_alerts(seeded_db, after_id=alerts[0]["id"]) == []


def test_autocomplete_choices(seeded_db: Session) -> None:
    choices = bot.autocomplete_choices(seeded_db, "stone")
    assert [v for _, v in choices] == ["13422", "13423"]
    assert "·" in choices[0][0]  # includes live price
    # Empty input suggests the watchlist
    assert bot.autocomplete_choices(seeded_db, "") == [("Golden Pearl", "13926")]


def test_price_embed(seeded_db: Session) -> None:
    embed = bot_embeds.price_embed(market.get_item_summary(seeded_db, 13926))
    assert embed.title == "Golden Pearl"
    assert embed.url.endswith("/13926")
    assert embed.color.value == bot_embeds.COLOR_DEAL
    assert "Umbral Market" in embed.footer.text
    assert {f.name for f in embed.fields} >= {"Lowest Buyout", "30d Median", "Z-Score"}


def test_watchlist_embed_marks_subscriptions(seeded_db: Session) -> None:
    watches = watchlist_service.list_watchlist(seeded_db)
    embed = bot_embeds.watchlist_embed(watches, {13926})
    assert "🔔" in embed.description
    assert bot_embeds.watchlist_embed([], set()).description.startswith("The watchlist is empty")


def test_fishing_and_arbitrage_embeds(seeded_db: Session) -> None:
    fishing = bot_embeds.fishing_embed(market.list_fishing_zones(seeded_db))
    assert len(fishing.fields) == 4
    arb = bot_embeds.arbitrage_embed([], "alchemy")
    assert arb.fields[0].name == "No profitable crafts"


def test_command_tree_registers_all_commands() -> None:
    client = bot.ForeverBot()
    names = {c.name for c in client.tree.get_commands()}
    assert names == {
        "price",
        "watch",
        "unwatch",
        "watchlist",
        "arbitrage",
        "fishing",
        "browse",
        "log",
        "pnl",
        "seasonality",
    }


def test_bot_ledger_and_seasonality_helpers(seeded_db: Session) -> None:
    logged = bot.log_trade_cmd(seeded_db, "Golden Pearl", "buy", 3, 1.5)
    assert logged is not None
    assert logged["item_name"] == "Golden Pearl"
    assert logged["quantity"] == 3

    seas = bot.lookup_seasonality(seeded_db, "Golden Pearl")
    assert seas is not None
    assert seas["sample_count"] > 0
    embed = bot_embeds.seasonality_embed(seas)
    assert "Golden Pearl" in (embed.title or "")


@pytest.mark.asyncio
async def test_deliver_alert_retries_failed_dm_without_duplicating_succeeded() -> None:
    import discord

    client = bot.ForeverBot()
    sent_to: list[str] = []
    fail_once = True

    class _FakeUser:
        def __init__(self, uid: str) -> None:
            self.uid = uid

        async def send(self, **_kwargs) -> None:
            nonlocal fail_once
            if self.uid == "222" and fail_once:
                fail_once = False
                resp = type("Resp", (), {"status": 503, "reason": "Unavailable"})()
                raise discord.HTTPException(resp, "transient error")
            sent_to.append(self.uid)

    client.get_user = lambda uid: _FakeUser(str(uid))  # type: ignore[method-assign]
    alert = {
        "id": 42,
        "item_id": 13926,
        "item_name": "Golden Pearl",
        "icon": "inv_misc_orb_03",
        "min_buyout": 6000,
        "baseline_median": 10000.0,
        "z_score": -2.0,
        "discount_pct": 40.0,
        "subscribers": ["111", "222"],
    }

    assert await client._deliver_alert(alert) is False
    assert sent_to == ["111"]

    # Retry delivers only to 222 without duplicating 111
    assert await client._deliver_alert(alert) is True
    assert sent_to == ["111", "222"]
