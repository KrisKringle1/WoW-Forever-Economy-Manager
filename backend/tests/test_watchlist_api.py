from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AlertSubscription
from app.services import watchlist as watchlist_service
from app.services.etl import seed_default_watchlist


def test_list_watchlist_includes_market_stats(client: TestClient) -> None:
    resp = client.get("/api/watchlist")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    pearl = data[0]
    assert pearl["item_id"] == 13926
    assert pearl["market"]["min_buyout"] == 6_000
    assert pearl["market"]["discount_pct"] == 40.0
    assert pearl["market"]["z_score"] < -1.5


def test_list_watchlist_without_market(client: TestClient) -> None:
    resp = client.get("/api/watchlist", params={"include_market": False})
    assert resp.status_code == 200
    assert "market" not in resp.json()[0]


def test_create_watch_resolves_name_from_catalog(client: TestClient) -> None:
    resp = client.post("/api/watchlist", json={"item_id": 13422, "z_threshold": 2.0})
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Stonescale Eel"
    assert body["z_threshold"] == 2.0
    assert body["enabled"] is True


def test_post_existing_watch_updates_and_returns_200(client: TestClient) -> None:
    resp = client.post(
        "/api/watchlist",
        json={"item_id": 13926, "discount_pct_threshold": 30.0, "notes": "updated"},
    )
    assert resp.status_code == 200
    assert resp.json()["discount_pct_threshold"] == 30.0
    assert resp.json()["notes"] == "updated"


def test_create_unknown_item_without_name_is_404(client: TestClient) -> None:
    resp = client.post("/api/watchlist", json={"item_id": 999999})
    assert resp.status_code == 404


def test_create_unknown_item_with_name_is_allowed(client: TestClient) -> None:
    resp = client.post("/api/watchlist", json={"item_id": 999999, "name": "Mystery Fish"})
    assert resp.status_code == 201
    assert resp.json()["market"]["min_buyout"] is None


def test_create_validates_thresholds(client: TestClient) -> None:
    resp = client.post("/api/watchlist", json={"item_id": 13422, "discount_pct_threshold": 150})
    assert resp.status_code == 422


def test_get_watch(client: TestClient) -> None:
    assert client.get("/api/watchlist/13926").status_code == 200
    assert client.get("/api/watchlist/13422").status_code == 404


def test_patch_watch_partial_update(client: TestClient) -> None:
    resp = client.patch("/api/watchlist/13926", json={"enabled": False})
    assert resp.status_code == 200
    body = resp.json()
    assert body["enabled"] is False
    assert body["notes"] == "jackpot"  # untouched fields preserved
    assert client.patch("/api/watchlist/13422", json={"enabled": False}).status_code == 404


def test_disabled_watch_excluded_from_sniper(client: TestClient) -> None:
    items = client.get("/api/sniper/opportunities").json()["items"]
    assert [i["item_id"] for i in items] == [13926]
    assert items[0]["is_deal"] is True

    client.patch("/api/watchlist/13926", json={"enabled": False})
    assert client.get("/api/sniper/opportunities").json()["items"] == []


def test_delete_watch_removes_subscriptions(client: TestClient, seeded_db: Session) -> None:
    watchlist_service.subscribe_user(seeded_db, 13926, "1234")
    resp = client.delete("/api/watchlist/13926")
    assert resp.status_code == 204
    assert client.get("/api/watchlist").json() == []
    assert seeded_db.query(AlertSubscription).count() == 0
    assert client.delete("/api/watchlist/13926").status_code == 404


def test_deleted_defaults_are_not_reseeded(seeded_db: Session) -> None:
    watchlist_service.delete_watch(seeded_db, 13926)
    watchlist_service.upsert_watch(
        seeded_db, watchlist_service.WatchlistCreate(item_id=13422)
    )
    assert seed_default_watchlist(seeded_db) == 0


def test_seed_on_empty_db(db_session: Session) -> None:
    assert seed_default_watchlist(db_session) > 0
    assert seed_default_watchlist(db_session) == 0


def test_subscriptions_are_idempotent(seeded_db: Session) -> None:
    assert watchlist_service.subscribe_user(seeded_db, 13926, "42") is True
    assert watchlist_service.subscribe_user(seeded_db, 13926, "42") is False
    assert watchlist_service.subscribers_for_item(seeded_db, 13926) == ["42"]
    assert watchlist_service.user_subscriptions(seeded_db, "42") == {13926}
    assert watchlist_service.unsubscribe_user(seeded_db, 13926, "42") is True
    assert watchlist_service.unsubscribe_user(seeded_db, 13926, "42") is False
