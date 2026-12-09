import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import EtlRun, Recipe, WatchlistItem
from app.services.etl import seed_default_watchlist, sync_recipes


class _StubUmbralClient:
    async def get_recipes(self, profession: str | None = None) -> dict:
        if profession == "engineering":
            raise RuntimeError("Upstream 503")
        if profession == "alchemy":
            return {
                "recipes": [
                    {
                        "recipe": 1001,
                        "spell": 2001,
                        "name": "Elixir of Mongoose",
                        "profession": "alchemy",
                        "product": 13452,
                        "qty": 1,
                        "reagents": [[13464, 2], [13463, 2]],
                        "skill": 280,
                    }
                ]
            }
        return {"recipes": []}


@pytest.mark.asyncio
async def test_sync_recipes_records_etl_run_and_skips_failing_profession(
    seeded_db: Session,
) -> None:
    count = await sync_recipes(seeded_db, _StubUmbralClient())  # type: ignore[arg-type]
    assert count == 1
    rec = seeded_db.get(Recipe, 1001)
    assert rec is not None
    assert rec.name == "Elixir of Mongoose"

    run = seeded_db.scalar(
        select(EtlRun).where(EtlRun.run_type == "recipes").order_by(EtlRun.id.desc())
    )
    assert run is not None
    assert run.status == "success"
    assert run.items_synced == 1


def test_seed_default_watchlist_does_not_reseed_after_full_deletion(seeded_db: Session) -> None:
    # Clear pre-seeded items and any marker, then verify seeding runs once and sticks.
    seeded_db.execute(delete(WatchlistItem))
    seeded_db.commit()

    added = seed_default_watchlist(seeded_db)
    assert added > 0

    # User deletes every watchlist item
    seeded_db.execute(delete(WatchlistItem))
    seeded_db.commit()

    # Subsequent startup must NOT repopulate defaults
    assert seed_default_watchlist(seeded_db) == 0
    assert seeded_db.scalars(select(WatchlistItem)).all() == []
