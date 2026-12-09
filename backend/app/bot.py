"""Forever Fish & Flip Discord bot: slash commands + targeted sniper alert relay.

Run with:  python -m app.bot   (requires DISCORD_BOT_TOKEN)

The bot shares the SQLAlchemy database and analytics services with the API. The API's
APScheduler ETL writes `AlertLog` rows; this bot polls for new rows and relays them to a
channel (optionally @mentioning a role) and DMs users subscribed via `/watch`.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass

import discord
from discord import app_commands
from discord.ext import tasks
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import bot_embeds
from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import AlertLog, Item, WatchlistItem
from app.schemas import WatchlistCreate
from app.services import ledger, market
from app.services import watchlist as watchlist_service
from app.services.analytics import format_copper

logger = logging.getLogger("forever.bot")


async def run_db[T](fn: Callable[..., T], *args, **kwargs) -> T:
    """Run a blocking DB function (taking a Session first) in a worker thread."""

    def _call() -> T:
        with SessionLocal() as db:
            return fn(db, *args, **kwargs)

    return await asyncio.to_thread(_call)


# --- Command logic (sync, DB-bound, unit-testable without Discord) -----------


@dataclass(frozen=True)
class WatchResult:
    item_id: int
    name: str
    created: bool
    subscribed: bool


def lookup_price(db: Session, query: str) -> dict | None:
    item = market.resolve_item(db, query)
    return market.get_item_summary(db, item.item_id) if item else None


def watch_item(
    db: Session,
    query: str,
    discord_user_id: str,
    z_threshold: float | None = None,
    discount_pct: float | None = None,
) -> WatchResult | None:
    item = market.resolve_item(db, query)
    if item is None:
        return None
    existing = db.get(WatchlistItem, item.item_id)
    payload = WatchlistCreate(
        item_id=item.item_id,
        name=item.name,
        category=existing.category if existing else "flip",
        z_threshold=z_threshold or (existing.z_threshold if existing else settings.default_z_threshold),
        discount_pct_threshold=discount_pct
        or (existing.discount_pct_threshold if existing else settings.default_discount_pct_threshold),
        enabled=True,
        notes=existing.notes if existing else "Added via Discord",
    )
    _, created = watchlist_service.upsert_watch(db, payload)
    subscribed = watchlist_service.subscribe_user(db, item.item_id, discord_user_id)
    return WatchResult(item.item_id, item.name, created, subscribed)


def unwatch_item(
    db: Session, query: str, discord_user_id: str, remove_from_watchlist: bool = False
) -> tuple[str, bool, bool] | None:
    """Returns (name, was_subscribed, removed_from_watchlist) or None if item is unknown."""
    item = market.resolve_item(db, query)
    if item is None:
        return None
    was_subscribed = watchlist_service.unsubscribe_user(db, item.item_id, discord_user_id)
    removed = remove_from_watchlist and watchlist_service.delete_watch(db, item.item_id)
    return item.name, was_subscribed, removed


def watchlist_for_user(db: Session, discord_user_id: str) -> tuple[list[dict], set[int]]:
    return (
        watchlist_service.list_watchlist(db),
        watchlist_service.user_subscriptions(db, discord_user_id),
    )


def max_alert_id(db: Session) -> int:
    return db.scalar(select(func.max(AlertLog.id))) or 0


def pending_alerts(db: Session, after_id: int, limit: int = 25) -> list[dict]:
    alerts = db.scalars(
        select(AlertLog).where(AlertLog.id > after_id).order_by(AlertLog.id).limit(limit)
    ).all()
    out = []
    for a in alerts:
        item = db.get(Item, a.item_id)
        out.append(
            {
                "id": a.id,
                "item_id": a.item_id,
                "item_name": a.item_name,
                "icon": item.icon if item else "",
                "min_buyout": a.min_buyout,
                "baseline_median": a.baseline_median,
                "z_score": a.z_score,
                "discount_pct": a.discount_pct,
                "subscribers": watchlist_service.subscribers_for_item(db, a.item_id),
            }
        )
    return out


def autocomplete_choices(db: Session, current: str) -> list[tuple[str, str]]:
    """(label, value) pairs: search results, or the watchlist when the input is empty."""
    if current.strip():
        results = market.search_items(db, current, limit=25)
    else:
        results = [
            {"item_id": w["item_id"], "name": w["name"], "min_buyout_formatted": None}
            for w in watchlist_service.list_watchlist(db, include_market=False)[:25]
        ]
    choices = []
    for r in results:
        price = r.get("min_buyout_formatted")
        label = f"{r['name']} · {price}" if price else r["name"]
        choices.append((label[:100], str(r["item_id"])))
    return choices


# --- Discord client -----------------------------------------------------------


class ForeverBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.alert_cursor = 0
        self._delivered_targets: dict[int, set[str]] = {}
        register_commands(self.tree)

    async def setup_hook(self) -> None:
        await asyncio.to_thread(Base.metadata.create_all, bind=engine)
        self.alert_cursor = await run_db(max_alert_id)

        if settings.discord_guild_id:
            guild = discord.Object(id=settings.discord_guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            logger.info("Synced %d commands to guild %s", len(synced), settings.discord_guild_id)
        else:
            synced = await self.tree.sync()
            logger.info("Synced %d global commands (may take up to 1h to appear)", len(synced))

        self.relay_alerts.change_interval(seconds=settings.bot_alert_poll_seconds)
        self.relay_alerts.start()

    async def on_ready(self) -> None:
        logger.info("Logged in as %s (alert cursor=%d)", self.user, self.alert_cursor)

    @tasks.loop(seconds=60)
    async def relay_alerts(self) -> None:
        try:
            alerts = await run_db(pending_alerts, self.alert_cursor)
        except Exception:
            logger.exception("Failed to load pending alerts")
            return
        for alert in alerts:
            if await self._deliver_alert(alert):
                self._delivered_targets.pop(alert["id"], None)
                self.alert_cursor = alert["id"]
            else:
                break

    @relay_alerts.before_loop
    async def _before_relay(self) -> None:
        await self.wait_until_ready()

    async def _deliver_alert(self, alert: dict) -> bool:
        embed = bot_embeds.alert_embed(
            item_id=alert["item_id"],
            item_name=alert["item_name"],
            icon=alert["icon"],
            min_buyout=alert["min_buyout"],
            baseline_median=alert["baseline_median"],
            z_score=alert["z_score"],
            discount_pct=alert["discount_pct"],
        )
        delivered = self._delivered_targets.setdefault(alert["id"], set())
        had_failure = False

        if settings.discord_alert_channel_id and "channel" not in delivered:
            channel = self.get_channel(settings.discord_alert_channel_id)
            if isinstance(channel, discord.abc.Messageable):
                role_id = settings.discord_alert_role_id
                try:
                    await channel.send(
                        content=f"<@&{role_id}>" if role_id else None,
                        embed=embed,
                        allowed_mentions=discord.AllowedMentions(roles=True),
                    )
                    delivered.add("channel")
                except discord.HTTPException:
                    had_failure = True
                    logger.exception("Failed to post alert %s to channel", alert["id"])
            else:
                had_failure = True
                logger.warning("Alert channel %s not found", settings.discord_alert_channel_id)

        for user_id in alert["subscribers"]:
            key = f"dm:{user_id}"
            if key in delivered:
                continue
            try:
                user = self.get_user(int(user_id)) or await self.fetch_user(int(user_id))
                await user.send(embed=embed)
                delivered.add(key)
            except discord.Forbidden:
                # User has DMs disabled; don't block other alerts retrying permanently.
                delivered.add(key)
                logger.warning("DMs disabled for user %s on alert %s", user_id, alert["id"])
            except discord.HTTPException:
                had_failure = True
                logger.warning("Could not DM alert %s to user %s", alert["id"], user_id)

        return not had_failure


async def item_autocomplete(
    _interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    choices = await run_db(autocomplete_choices, current)
    return [app_commands.Choice(name=label, value=value) for label, value in choices]


def lookup_seasonality(db: Session, query: str, days: int = 30) -> dict | None:
    item = market.resolve_item(db, query)
    if item is None:
        return None
    return market.get_item_seasonality(db, item.item_id, days=days)


def log_trade_cmd(
    db: Session,
    query: str,
    side: str,
    quantity: int,
    price_gold: float,
    notes: str = "Discord /log",
) -> dict | None:
    item = market.resolve_item(db, query)
    if item is None:
        return None
    unit_price_copper = round(price_gold * 10_000)
    trade = ledger.create_trade(
        db,
        house_id=settings.house_id,
        item_id=item.item_id,
        item_name=item.name,
        side=side,
        quantity=quantity,
        unit_price_copper=unit_price_copper,
        notes=notes,
    )
    return {
        "item_name": trade.item_name,
        "side": trade.side,
        "quantity": trade.quantity,
        "unit_price_formatted": format_copper(trade.unit_price_copper),
        "total_formatted": format_copper(trade.quantity * trade.unit_price_copper),
    }


def register_commands(tree: app_commands.CommandTree) -> None:
    @tree.command(name="price", description="Live buyout, 30d median, Z-score and supply")
    @app_commands.describe(item="Item name or ID")
    @app_commands.autocomplete(item=item_autocomplete)
    async def price(interaction: discord.Interaction, item: str) -> None:
        await interaction.response.defer(thinking=True)
        summary = await run_db(lookup_price, item)
        if summary is None:
            await interaction.followup.send(f"No item found matching **{item}**.")
            return
        await interaction.followup.send(embed=bot_embeds.price_embed(summary))

    @tree.command(name="watch", description="Watch an item and get DM sniper alerts")
    @app_commands.describe(
        item="Item name or ID",
        z_threshold="Alert when Z-score <= -this (default 1.5)",
        discount_pct="Alert when this % below the 30d median (default 20)",
    )
    @app_commands.autocomplete(item=item_autocomplete)
    async def watch(
        interaction: discord.Interaction,
        item: str,
        z_threshold: app_commands.Range[float, 0.1, 10.0] | None = None,
        discount_pct: app_commands.Range[float, 1.0, 99.0] | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        result = await run_db(
            watch_item, item, str(interaction.user.id), z_threshold, discount_pct
        )
        if result is None:
            await interaction.followup.send(f"No item found matching **{item}**.")
            return
        verb = "Added" if result.created else "Updated"
        dm = "You'll get DM alerts." if result.subscribed else "You're already getting DM alerts."
        await interaction.followup.send(f"✅ {verb} **{result.name}** on the watchlist. {dm}")

    @tree.command(name="unwatch", description="Stop DM alerts for an item")
    @app_commands.describe(
        item="Item name or ID",
        remove="Also remove it from the shared watchlist (requires Manage Server)",
    )
    @app_commands.autocomplete(item=item_autocomplete)
    async def unwatch(interaction: discord.Interaction, item: str, remove: bool = False) -> None:
        if remove:
            perms = getattr(interaction.user, "guild_permissions", None)
            if perms is None or not perms.manage_guild:
                await interaction.response.send_message(
                    "Removing items from the shared watchlist requires **Manage Server**.",
                    ephemeral=True,
                )
                return
        await interaction.response.defer(ephemeral=True, thinking=True)
        result = await run_db(unwatch_item, item, str(interaction.user.id), remove)
        if result is None:
            await interaction.followup.send(f"No item found matching **{item}**.")
            return
        name, was_subscribed, removed = result
        parts = [
            f"🔕 Stopped DM alerts for **{name}**."
            if was_subscribed
            else f"You weren't subscribed to **{name}**."
        ]
        if removed:
            parts.append("Removed from the shared watchlist.")
        await interaction.followup.send(" ".join(parts))

    @tree.command(name="watchlist", description="Show the watchlist with live prices")
    async def watchlist(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        watches, subs = await run_db(watchlist_for_user, str(interaction.user.id))
        await interaction.followup.send(embed=bot_embeds.watchlist_embed(watches, subs))

    @tree.command(name="arbitrage", description="Most profitable crafts vs. selling raw mats")
    @app_commands.describe(profession="Filter by profession")
    @app_commands.choices(
        profession=[
            app_commands.Choice(name="Cooking", value="cooking"),
            app_commands.Choice(name="Alchemy", value="alchemy"),
        ]
    )
    async def arbitrage_cmd(
        interaction: discord.Interaction,
        profession: app_commands.Choice[str] | None = None,
    ) -> None:
        await interaction.response.defer(thinking=True)
        prof = profession.value if profession else None
        recipes = await run_db(market.list_craft_arbitrage, prof, 10)
        await interaction.followup.send(embed=bot_embeds.arbitrage_embed(recipes, prof))

    @tree.command(name="fishing", description="Fishing zones ranked by gold per hour")
    async def fishing(interaction: discord.Interaction) -> None:
        await interaction.response.defer(thinking=True)
        zones = await run_db(market.list_fishing_zones)
        await interaction.followup.send(embed=bot_embeds.fishing_embed(zones))

    @tree.command(name="browse", description="Browse AH items by category or profession")
    @app_commands.describe(
        category="Item category slug (e.g. herb, meat_fish, consumable, trade_goods)",
        profession="Crafting profession (e.g. alchemy, cooking, engineering)",
    )
    async def browse(
        interaction: discord.Interaction,
        category: str | None = None,
        profession: str | None = None,
    ) -> None:
        if not category and not profession:
            await interaction.response.send_message(
                "Provide at least a `category` or `profession` to browse.", ephemeral=True
            )
            return
        await interaction.response.defer(thinking=True)
        results = await run_db(
            market.search_items,
            "",
            12,
            None,
            category,
            profession.lower() if profession else None,
        )
        await interaction.followup.send(
            embed=bot_embeds.browse_embed(results, category, profession)
        )

    @tree.command(name="log", description="Log a buy or sell trade to your portfolio ledger")
    @app_commands.describe(
        side="Buy or sell",
        item="Item name or ID",
        quantity="Number of units",
        price_gold="Unit price in gold (e.g. 1.5 for 1g 50s)",
    )
    @app_commands.choices(
        side=[
            app_commands.Choice(name="Buy", value="buy"),
            app_commands.Choice(name="Sell", value="sell"),
        ]
    )
    @app_commands.autocomplete(item=item_autocomplete)
    async def log_cmd(
        interaction: discord.Interaction,
        side: app_commands.Choice[str],
        item: str,
        quantity: app_commands.Range[int, 1, 100000],
        price_gold: app_commands.Range[float, 0.0, 1000000.0],
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        logged = await run_db(log_trade_cmd, item, side.value, quantity, price_gold)
        if logged is None:
            await interaction.followup.send(f"No item found matching **{item}**.")
            return
        emoji = "🟢" if logged["side"] == "buy" else "🔵"
        await interaction.followup.send(
            f"{emoji} Logged **{logged['side'].upper()}** {logged['quantity']}× **{logged['item_name']}** @ `{logged['unit_price_formatted']}` (Total: `{logged['total_formatted']}`)."
        )

    @tree.command(name="pnl", description="Show portfolio realized & unrealized P&L summary")
    async def pnl_cmd(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        summary = await run_db(
            lambda db: ledger.compute_ledger_summary(db, house_id=settings.house_id)
        )
        await interaction.followup.send(embed=bot_embeds.pnl_embed(summary))

    @tree.command(name="seasonality", description="Show best buy & raid-night sell windows for an item")
    @app_commands.describe(item="Item name or ID")
    @app_commands.autocomplete(item=item_autocomplete)
    async def seasonality_cmd(interaction: discord.Interaction, item: str) -> None:
        await interaction.response.defer(thinking=True)
        data = await run_db(lookup_seasonality, item)
        if data is None:
            await interaction.followup.send(f"No price history found for **{item}**.")
            return
        await interaction.followup.send(embed=bot_embeds.seasonality_embed(data))


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    if not settings.discord_bot_token:
        raise SystemExit("DISCORD_BOT_TOKEN is not set. See .env.example.")
    ForeverBot().run(settings.discord_bot_token, log_handler=None)


if __name__ == "__main__":
    main()
