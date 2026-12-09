from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import Item, PriceSnapshot, WatchlistItem

HOUSE = settings.house_id
DAY = 86_400
LATEST_TS = 1_700_000_000


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def seeded_db(db_session: Session) -> Session:
    """Small catalog: 3 items with 10 days of daily history + a latest hourly scan."""
    db_session.add_all(
        [
            Item(item_id=13926, name="Golden Pearl", icon="inv_misc_orb_03", quality=2),
            Item(item_id=13422, name="Stonescale Eel", icon="inv_fishingchair", quality=1),
            Item(item_id=13423, name="Stonescale Oil", icon="inv_potion_100", quality=1),
        ]
    )
    history = {13926: 10_000, 13422: 2_000, 13423: 5_000}
    for item_id, base in history.items():
        for d in range(10, 0, -1):
            jitter = (d % 3 - 1) * base // 50  # small +/- 2% wobble
            db_session.add(
                PriceSnapshot(
                    house_id=HOUSE,
                    item_id=item_id,
                    ts=LATEST_TS - d * DAY,
                    granularity="1d",
                    min_buyout=base + jitter,
                    market_value=base + jitter,
                    median_price=base + jitter,
                    quantity=50,
                )
            )
    # Latest hourly scan: Golden Pearl is a 40% dip, others normal.
    latest = {13926: 6_000, 13422: 2_000, 13423: 5_000}
    for item_id, price in latest.items():
        db_session.add(
            PriceSnapshot(
                house_id=HOUSE,
                item_id=item_id,
                ts=LATEST_TS,
                granularity="1h",
                min_buyout=price,
                market_value=price,
                median_price=price,
                quantity=12,
                sold_per_day=8.5,
            )
        )
    db_session.add(
        WatchlistItem(item_id=13926, name="Golden Pearl", category="pearl", notes="jackpot")
    )
    db_session.commit()
    return db_session


@pytest.fixture()
def client(seeded_db: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield seeded_db

    app.dependency_overrides[get_db] = _override_get_db
    # Not used as a context manager -> lifespan (scheduler / real DB seeding) is skipped.
    yield TestClient(app)
    app.dependency_overrides.clear()
