import argparse
import asyncio
import json

from app.db import Base, SessionLocal, engine
from app.services.etl import (
    run_hourly_scan,
    seed_default_watchlist,
    seed_house_history,
    sync_recipes,
)
from app.services.umbral_client import UmbralMarketClient


async def _run_sync(seed: bool) -> dict:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    client = UmbralMarketClient()
    try:
        seed_default_watchlist(db)
        seeded_days = 0
        synced_recipes = 0
        if seed:
            seeded_days = await seed_house_history(db, client)
            synced_recipes = await sync_recipes(db, client)
        scan = await run_hourly_scan(db, client)
        return {"seeded_days": seeded_days, "synced_recipes": synced_recipes, **scan}
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Forever Fish & Flip CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sync_cmd = sub.add_parser("sync", help="Run AH ETL sync and evaluate Discord sniper alerts")
    sync_cmd.add_argument("--seed", action="store_true", help="Seed 35d history and recipes first")
    args = parser.parse_args()

    if args.command == "sync":
        result = asyncio.run(_run_sync(seed=args.seed))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
