"""Pure Discord embed builders for the bot (no network / client state, easy to unit test)."""

import discord

from app.config import settings
from app.services.analytics import format_copper
from app.services.market import icon_url, umbral_item_url

FOOTER = "Data by Umbral Market · umbralmarket.com/forever"
MARKET_LABEL = f"{settings.region.upper()} · Set {settings.realm_set} · {settings.faction.title()}"

COLOR_DEAL = 0x10B981  # emerald
COLOR_NEUTRAL = 0x5865F2  # discord blurple
COLOR_PRICEY = 0xF59E0B  # amber
COLOR_GOLD = 0xEAB308


def _fmt_pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.1f}%"


def _fmt_z(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2f}σ"


def _deal_badge(discount_pct: float | None, z_score: float | None) -> str:
    if discount_pct is None:
        return ""
    if discount_pct >= settings.default_discount_pct_threshold or (
        z_score is not None and z_score <= -abs(settings.default_z_threshold)
    ):
        return "🟢"
    if discount_pct <= -settings.default_discount_pct_threshold:
        return "🔴"
    return "⚪"


def price_embed(summary: dict) -> discord.Embed:
    discount = summary.get("discount_pct")
    z = summary.get("z_score")
    if summary.get("min_buyout") is None:
        color = COLOR_NEUTRAL
        description = f"No live listings on `{MARKET_LABEL}` in the latest scan."
    else:
        badge = _deal_badge(discount, z)
        color = COLOR_DEAL if badge == "🟢" else COLOR_PRICEY if badge == "🔴" else COLOR_NEUTRAL
        # Positive discount = below median, so show it as a negative delta vs. the median.
        delta = -discount if discount is not None else None
        description = f"{badge} **{_fmt_pct(delta)}** vs. 30d median on `{MARKET_LABEL}`"

    embed = discord.Embed(
        title=summary["name"],
        url=summary.get("umbral_url") or umbral_item_url(summary["item_id"]),
        description=description,
        color=color,
    )
    if summary.get("min_buyout") is not None:
        embed.add_field(name="Lowest Buyout", value=summary["min_buyout_formatted"], inline=True)
        embed.add_field(name="30d Median", value=summary["median_30d_formatted"], inline=True)
        embed.add_field(name="Z-Score", value=_fmt_z(z), inline=True)
        embed.add_field(name="Qty Listed", value=str(summary.get("quantity") or 0), inline=True)
        sold = summary.get("sold_per_day")
        embed.add_field(
            name="Sold / Day", value=f"{sold:,.1f}" if sold is not None else "—", inline=True
        )
        embed.add_field(name="Samples", value=str(summary.get("sample_count", 0)), inline=True)
    if summary.get("icon"):
        embed.set_thumbnail(url=icon_url(summary["icon"]))
    embed.set_footer(text=f"Item {summary['item_id']} · {FOOTER}")
    return embed


def watchlist_embed(watches: list[dict], subscribed_ids: set[int]) -> discord.Embed:
    embed = discord.Embed(
        title=f"Watchlist · {len(watches)} item{'s' if len(watches) != 1 else ''}",
        color=COLOR_NEUTRAL,
    )
    if not watches:
        embed.description = "The watchlist is empty. Add something with `/watch`."
        embed.set_footer(text=FOOTER)
        return embed

    lines = []
    for w in watches:
        m = w.get("market") or {}
        bell = "🔔" if w["item_id"] in subscribed_ids else "▫️"
        state = "" if w["enabled"] else " ⏸️"
        price = m.get("min_buyout_formatted") or "no listings"
        badge = _deal_badge(m.get("discount_pct"), m.get("z_score"))
        lines.append(
            f"{bell} {badge} [{w['name']}]({umbral_item_url(w['item_id'])}){state} — "
            f"{price} · z {_fmt_z(m.get('z_score'))} · {_fmt_pct(m.get('discount_pct'))} off"
        )

    description = ""
    for i, line in enumerate(lines):
        if len(description) + len(line) + 1 > 3900:
            description += f"\n…and {len(lines) - i} more"
            break
        description += line + "\n"
    embed.description = description.rstrip()
    embed.set_footer(text=f"🔔 = you get DM alerts · ⏸️ = paused · {FOOTER}")
    return embed


def arbitrage_embed(recipes: list[dict], profession: str | None) -> discord.Embed:
    label = profession.title() if profession else "All Professions"
    embed = discord.Embed(
        title=f"Craft vs. Raw Arbitrage · {label}",
        description=f"Net of {settings.ah_cut_rate:.0%} AH cut, priced at live min buyouts.",
        color=COLOR_GOLD,
    )
    profitable = [r for r in recipes if r["net_profit"] > 0]
    if not profitable:
        embed.add_field(name="No profitable crafts", value="Raw mats currently win. 🐟")
    for r in profitable[:10]:
        sold = r.get("sold_per_day")
        liq_tier = r.get("liquidity_tier", "low")
        liquidity = f" · {sold:,.0f}/day" if sold is not None else ""
        savings = r.get("savings_vs_direct") or 0
        dag_note = f" · DAG saves {r['savings_vs_direct_formatted']}" if savings > 0 else ""
        embed.add_field(
            name=f"{r['name']} ({r['profession']} · {liq_tier} liq)",
            value=(
                f"[+{r['net_profit_formatted']}]({r['umbral_url']}) · ROI {r['roi_pct']:.0f}%\n"
                f"Mats {r['reagent_cost_formatted']} → Sells {r['net_revenue_formatted']}{liquidity}{dag_note}"
            ),
            inline=False,
        )
    embed.set_footer(text=FOOTER)
    return embed


def browse_embed(
    results: list[dict], category: str | None, profession: str | None
) -> discord.Embed:
    parts = [p for p in (category, profession) if p]
    label = " · ".join(p.replace("_", " ").title() for p in parts) or "Catalog"
    embed = discord.Embed(
        title=f"Market Browser · {label}",
        color=COLOR_DEAL,
    )
    if not results:
        embed.description = "No items matched those filters."
        embed.set_footer(text=FOOTER)
        return embed
    lines = []
    for r in results[:12]:
        price = r.get("min_buyout_formatted") or "no listings"
        qty = f" ({r['quantity']} listed)" if r.get("quantity") is not None else ""
        lines.append(f"• [{r['name']}]({r['umbral_url']}) — **{price}**{qty}")
    embed.description = "\n".join(lines)
    embed.set_footer(text=f"Use /watch <item> to track · {FOOTER}")
    return embed


def fishing_embed(zones: list[dict]) -> discord.Embed:
    embed = discord.Embed(
        title="Fishing Zones · Gold per Hour",
        description=f"Expected value net of {settings.ah_cut_rate:.0%} AH cut at live prices.",
        color=0x0EA5E9,
    )
    for rank, z in enumerate(zones, start=1):
        top = sorted(z["drops"], key=lambda d: d["ev_copper_per_hour"], reverse=True)[:3]
        drops = ", ".join(f"{d['name']} ({d['ev_formatted']}/h)" for d in top)
        embed.add_field(
            name=f"{rank}. {z['zone']} — {z['net_ev_formatted']}/h",
            value=f"Lv {z['level_range']} · {drops}\n*{z['notes']}*",
            inline=False,
        )
    embed.set_footer(text=FOOTER)
    return embed


def alert_embed(
    item_id: int,
    item_name: str,
    icon: str,
    min_buyout: int,
    baseline_median: float,
    z_score: float,
    discount_pct: float,
) -> discord.Embed:
    url = umbral_item_url(item_id)
    embed = discord.Embed(
        title=f"🎯 Sniper Alert: {item_name}",
        url=url,
        description=f"**{discount_pct:.1f}% below** 30d median on `{MARKET_LABEL}`",
        color=COLOR_DEAL,
    )
    embed.add_field(name="Lowest Buyout", value=format_copper(min_buyout), inline=True)
    embed.add_field(name="30d Median", value=format_copper(baseline_median), inline=True)
    embed.add_field(name="Z-Score", value=_fmt_z(z_score), inline=True)
    if icon:
        embed.set_thumbnail(url=icon_url(icon))
    embed.set_footer(text=FOOTER)
    return embed


def pnl_embed(summary: dict) -> discord.Embed:
    realized = summary["total_realized_pnl_copper"]
    color = COLOR_DEAL if realized >= 0 else 0xEF4444
    embed = discord.Embed(
        title=f"📒 Portfolio & P&L — {MARKET_LABEL}",
        description=(
            f"**Trades:** {summary['trade_count']} | "
            f"**Win Rate:** {summary['win_rate_pct']:.1f}% | "
            f"**Open Positions:** {summary['open_positions_count']}"
        ),
        color=color,
    )
    embed.add_field(
        name="Realized P&L",
        value=summary["total_realized_pnl_formatted"],
        inline=True,
    )
    embed.add_field(
        name="Unrealized P&L",
        value=summary["total_unrealized_pnl_formatted"],
        inline=True,
    )
    embed.add_field(
        name="Net Sales",
        value=summary["total_sold_net_formatted"],
        inline=True,
    )
    open_pos = [p for p in summary["positions"] if p["open_qty"] > 0][:6]
    if open_pos:
        lines = [
            f"• **{p['item_name']}** ({p['open_qty']}×) — Avg `{p['avg_cost_formatted']}` | Unrealized `{p['unrealized_pnl_formatted']}`"
            for p in open_pos
        ]
        embed.add_field(name="Top Open Positions", value="\n".join(lines), inline=False)
    embed.set_footer(text=FOOTER)
    return embed


def seasonality_embed(data: dict) -> discord.Embed:
    granularity = data.get("granularity", "1h")
    mode_label = "daily fallback · UTC" if granularity == "1d" else "UTC"
    embed = discord.Embed(
        title=f"🗓️ Raid-Night Seasonality: {data['name']}",
        url=data["umbral_url"],
        description=f"Last {data['days']}d ({data['sample_count']} samples) · Mean: **{data['overall_mean_formatted']}** ({mode_label})",
        color=COLOR_NEUTRAL,
    )
    if data.get("is_flat"):
        embed.add_field(
            name="➖ Price Spread",
            value="Flat price across observed windows (no buy/sell spread).",
            inline=False,
        )
    else:
        buy_w = data.get("best_buy_window")
        sell_w = data.get("best_sell_window")
        if buy_w:
            when = buy_w["day_name"] if granularity == "1d" else f"{buy_w['day_name']} {buy_w['hour_of_day']:02d}:00 UTC"
            embed.add_field(
                name="🟢 Best Buy Window",
                value=f"{when}\n`{buy_w['avg_price_formatted']}` ({buy_w['relative_pct']:+.1f}%)",
                inline=True,
            )
        if sell_w:
            when = sell_w["day_name"] if granularity == "1d" else f"{sell_w['day_name']} {sell_w['hour_of_day']:02d}:00 UTC"
            embed.add_field(
                name="🔴 Peak Sell Window",
                value=f"{when}\n`{sell_w['avg_price_formatted']}` ({sell_w['relative_pct']:+.1f}%)",
                inline=True,
            )
    embed.set_footer(text=FOOTER)
    return embed
