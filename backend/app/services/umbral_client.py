from typing import Any

import httpx

from app.config import settings


class UmbralMarketClient:
    """Async HTTP client for the WoW: Forever Umbral Market JSON API."""

    def __init__(
        self,
        base_url: str = settings.umbral_base_url,
        user_agent: str = settings.user_agent,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {
            "User-Agent": user_agent,
            "Accept-Encoding": "gzip",
        }
        self.timeout = timeout

    async def get_houses(self, region: str = settings.region) -> dict[str, Any]:
        async with httpx.AsyncClient(headers=self.headers, timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/houses", params={"region": region})
            resp.raise_for_status()
            return resp.json()

    async def get_items(
        self,
        region: str = settings.region,
        realm_set: str = settings.realm_set,
        faction: str = settings.faction,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(headers=self.headers, timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/items",
                params={"region": region, "set": realm_set, "faction": faction},
            )
            resp.raise_for_status()
            return resp.json()

    async def get_house_history(
        self,
        region: str = settings.region,
        house_id: int = settings.house_id,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(headers=self.headers, timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/history",
                params={"region": region, "house": house_id},
            )
            resp.raise_for_status()
            return resp.json()

    async def get_recipes(self, profession: str | None = None) -> dict[str, Any]:
        params = {"profession": profession} if profession else {}
        async with httpx.AsyncClient(headers=self.headers, timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/recipes", params=params)
            resp.raise_for_status()
            return resp.json()
