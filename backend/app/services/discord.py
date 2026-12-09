import logging
from typing import Any

import httpx

from app.config import settings
from app.services.analytics import PriceStats, format_copper

logger = logging.getLogger(__name__)


def build_sniper_embed(
    item_id: int,
    item_name: str,
    icon: str,
    min_buyout: int,
    quantity: int,
    stats: PriceStats,
    region: str = settings.region,
    realm_set: str = settings.realm_set,
    faction: str = settings.faction,
) -> dict[str, Any]:
    item_url = f"https://umbralmarket.com/forever/item/{item_id}"
    embed: dict[str, Any] = {
        "title": f"Sniper Alert: {item_name}",
        "url": item_url,
        "color": 0x10B981,
        "description": (
            f"**{stats.discount_pct:.1f}% below** 30d median on "
            f"`{region.upper()} · Set {realm_set} · {faction.title()}`\n"
            f"[View on Umbral Market]({item_url})"
        ),
        "fields": [
            {"name": "Lowest Buyout", "value": format_copper(min_buyout), "inline": True},
            {"name": "30d Median", "value": format_copper(stats.median), "inline": True},
            {"name": "Z-Score", "value": f"{stats.z_score:.2f}σ", "inline": True},
            {"name": "Qty Listed", "value": str(quantity), "inline": True},
            {"name": "Samples", "value": f"{stats.sample_count}d", "inline": True},
        ],
        "footer": {
            "text": "Data by Umbral Market · https://umbralmarket.com/forever",
        },
    }
    if icon:
        embed["thumbnail"] = {
            "url": f"https://wow.zamimg.com/images/wow/icons/large/{icon}.jpg"
        }
    return embed


async def send_discord_sniper_alert(
    item_id: int,
    item_name: str,
    icon: str,
    min_buyout: int,
    quantity: int,
    stats: PriceStats,
    webhook_url: str = settings.discord_webhook_url,
) -> bool:
    embed = build_sniper_embed(
        item_id=item_id,
        item_name=item_name,
        icon=icon,
        min_buyout=min_buyout,
        quantity=quantity,
        stats=stats,
    )
    if not webhook_url:
        logger.info(
            "[DRY-RUN DISCORD ALERT] %s (%s) | buyout=%s | median=%s | z=%.2f | -%.1f%%",
            item_name,
            item_id,
            format_copper(min_buyout),
            format_copper(stats.median),
            stats.z_score,
            stats.discount_pct,
        )
        return False

    payload = {
        "username": "Forever Fish & Flip Sniper",
        "embeds": [embed],
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(webhook_url, json=payload)
        resp.raise_for_status()
    return True
