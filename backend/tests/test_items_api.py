from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.market import resolve_item


def test_search_ranks_prefix_before_substring(client: TestClient) -> None:
    resp = client.get("/api/items/search", params={"q": "stone"})
    assert resp.status_code == 200
    names = [r["name"] for r in resp.json()["results"]]
    assert names == ["Stonescale Eel", "Stonescale Oil"]


def test_search_ranks_word_match_before_mid_word_substring(
    client: TestClient, seeded_db: Session
) -> None:
    from app.models import Item

    seeded_db.add(Item(item_id=3859, name="Steel Bar"))
    seeded_db.commit()
    names = [r["name"] for r in client.get("/api/items/search", params={"q": "eel"}).json()["results"]]
    assert names == ["Stonescale Eel", "Steel Bar"]


def test_search_is_case_insensitive_substring(client: TestClient) -> None:
    results = client.get("/api/items/search", params={"q": "PEARL"}).json()["results"]
    assert len(results) == 1
    pearl = results[0]
    assert pearl["item_id"] == 13926
    assert pearl["min_buyout"] == 6_000
    assert pearl["is_watched"] is True
    assert pearl["umbral_url"].endswith("/13926")


def test_search_by_item_id(client: TestClient) -> None:
    results = client.get("/api/items/search", params={"q": "13423"}).json()["results"]
    assert results[0]["name"] == "Stonescale Oil"
    assert results[0]["is_watched"] is False


def test_search_respects_limit_and_validation(client: TestClient) -> None:
    results = client.get("/api/items/search", params={"q": "s", "limit": 1}).json()["results"]
    assert len(results) == 1
    assert client.get("/api/items/search", params={"q": ""}).status_code == 422
    assert client.get("/api/items/search").status_code == 422


def test_search_no_results(client: TestClient) -> None:
    assert client.get("/api/items/search", params={"q": "zzz"}).json()["results"] == []


def test_item_summary(client: TestClient) -> None:
    resp = client.get("/api/items/13926")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Golden Pearl"
    assert body["min_buyout"] == 6_000
    assert body["sample_count"] == 10
    assert body["discount_pct"] == 40.0
    assert client.get("/api/items/424242").status_code == 404


def test_item_history_window_and_granularity(client: TestClient) -> None:
    body = client.get("/api/items/13926/history").json()
    assert len(body["points"]) == 11  # 10 daily + 1 hourly
    assert body["points"][-1]["granularity"] == "1h"
    assert body["points"] == sorted(body["points"], key=lambda p: p["ts"])

    daily = client.get("/api/items/13926/history", params={"granularity": "1d"}).json()
    assert {p["granularity"] for p in daily["points"]} == {"1d"}

    short = client.get("/api/items/13926/history", params={"days": 3}).json()
    assert len(short["points"]) == 4  # 3 daily + hourly at the cutoff edge

    assert client.get("/api/items/424242/history").status_code == 404


def test_resolve_item(seeded_db: Session) -> None:
    assert resolve_item(seeded_db, "13926").name == "Golden Pearl"
    assert resolve_item(seeded_db, "golden pearl").item_id == 13926
    assert resolve_item(seeded_db, "eel").item_id == 13422
    assert resolve_item(seeded_db, "nope") is None
    assert resolve_item(seeded_db, "  ") is None


def test_search_by_category_and_profession_without_query(
    client: TestClient, seeded_db: Session
) -> None:
    from app.models import Item, Recipe

    seeded_db.add(Item(item_id=3818, name="Fadeleaf", item_class=7, item_subclass=9))
    seeded_db.add(Item(item_id=6657, name="Savory Deviate Delight", item_class=0, item_subclass=5))
    seeded_db.add(
        Recipe(
            recipe_id=9001,
            name="Stonescale Oil",
            profession="alchemy",
            product_item_id=13423,
            product_qty=1,
            reagents=[[13422, 2]],
        )
    )
    seeded_db.commit()

    # Browse herbs without text query
    herbs = client.get("/api/items/search", params={"category": "herb"}).json()["results"]
    assert [h["name"] for h in herbs] == ["Fadeleaf"]
    assert herbs[0]["category_label"] == "Herbs"

    # Browse alchemy reagents without text query
    reagents = client.get(
        "/api/items/search",
        params={"profession": "alchemy", "profession_role": "reagent"},
    ).json()["results"]
    assert [r["item_id"] for r in reagents] == [13422]

    # Facets endpoint returns categories & professions
    facets = client.get("/api/items/facets").json()
    assert any(c["slug"] == "herb" for c in facets["categories"])
    assert "alchemy" in facets["professions"]


def test_health_includes_catalog_and_sync_telemetry(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["catalog"]["items"] >= 3
    assert "last_sync" in body


def test_item_seasonality_endpoint(client: TestClient) -> None:
    resp = client.get("/api/items/13926/seasonality?days=30")
    assert resp.status_code == 200
    body = resp.json()
    assert body["item_id"] == 13926
    assert body["sample_count"] > 0
    assert body["best_buy_window"] is not None
    assert body["best_sell_window"] is not None
    assert len(body["cells"]) >= 1

    missing = client.get("/api/items/999999/seasonality")
    assert missing.status_code == 404
