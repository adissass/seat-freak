"""Issue #25: each named seed scenario produces the API outcome documented in database/seeds/README.md."""

from datetime import UTC, datetime, time, timedelta

import pytest
from sqlalchemy import select

from backend.models import Movie, TicketListing, User
from backend.tests.api.conftest import auth
from database.seeds import seed as seed_module
from database.seeds.scenarios import SPARSE_MOVIE_TITLE, TZ, scenario_event_id
from database.seeds.seed import seed

SCENARIO_KEYS = ["multi-seller", "unavailable-seller", "no-price", "time-tba", "late-night", "cancelled", "price-drop"]


@pytest.fixture
def seeded(db, monkeypatch):
    monkeypatch.setattr(seed_module, "hash_password", lambda password: f"hashed:{password}")
    seed(db)
    db.flush()
    demo = db.scalar(select(User).where(User.email == "demo@example.com"))
    return {"headers": auth(demo), "event": lambda key: scenario_event_id(db, key)}


def summary(client, event_id: int) -> dict:
    name = client.get(f"/api/events/{event_id}").json()["name"]
    return next(e for e in client.get("/api/events", params={"q": name}).json()["items"] if e["id"] == event_id)


def listing_id(db, event_id: int, source: str) -> int:
    return db.scalar(select(TicketListing.id).where(TicketListing.event_id == event_id, TicketListing.source_code == source))


def test_every_scenario_key_resolves(seeded):
    assert all(seeded["event"](key) for key in SCENARIO_KEYS)
    assert seeded["event"]("not-a-scenario") is None


def test_multi_seller_cheapest_is_seller_a(client, seeded):
    event_id = seeded["event"]("multi-seller")
    found = summary(client, event_id)
    assert (found["cheapest_price"], found["cheapest_source"]) == (32.5, "demo-seller-a")
    by_source = client.get(f"/api/cheapest/events/{event_id}").json()["by_source"]
    assert [(p["source"], p["min_price"]) for p in by_source] == [("demo-seller-a", 32.5), ("seed", 34.0), ("demo-seller-b", 35.0)]


def test_unavailable_seller_is_flagged_and_cannot_be_ordered(client, db, seeded):
    event_id = seeded["event"]("unavailable-seller")
    sources = {s["source"]: s["sale_status"] for s in client.get(f"/api/events/{event_id}").json()["sources"]}
    assert (sources["demo-seller-a"], sources["demo-seller-b"]) == ("soldout", "onsale")

    def order(source):
        body = {"listing_id": listing_id(db, event_id, source), "quantity": 1}
        return client.post("/api/orders", headers=seeded["headers"], json=body).status_code

    assert (order("demo-seller-a"), order("demo-seller-b")) == (409, 201)


def test_no_price_event_has_no_offer(client, seeded):
    event_id = seeded["event"]("no-price")
    assert summary(client, event_id)["cheapest_price"] is None
    assert client.get(f"/api/cheapest/events/{event_id}").json()["cheapest"] is None


def test_time_tba_event_is_stored_at_local_midnight(client, seeded):
    event = client.get(f"/api/events/{seeded['event']('time-tba')}").json()
    local = datetime.fromisoformat(event["starts_at"]).astimezone(TZ)
    assert (event["time_tba"], event["timezone"], local.time()) == (True, "America/New_York", time(0, 0))


def test_late_night_event_is_on_the_next_utc_date(client, seeded):
    starts = datetime.fromisoformat(client.get(f"/api/events/{seeded['event']('late-night')}").json()["starts_at"])
    local = starts.astimezone(TZ)
    assert local.time() == time(23, 30)
    assert starts.astimezone(UTC).date() == local.date() + timedelta(days=1)


def test_cancelled_event_cannot_be_ordered(client, db, seeded):
    event_id = seeded["event"]("cancelled")
    assert client.get(f"/api/events/{event_id}").json()["status"] == "cancelled"
    body = {"listing_id": listing_id(db, event_id, "seed"), "quantity": 1}
    assert client.post("/api/orders", headers=seeded["headers"], json=body).status_code == 409


def test_price_drop_has_a_falling_history(client, seeded):
    history = client.get(f"/api/events/{seeded['event']('price-drop')}").json()["price_history"]
    assert [p["min_price"] for p in history] == [60.0, 52.0, 45.0, 38.0]


def test_sparse_fictional_movie_has_no_optional_metadata_and_one_unpriced_showtime(client, db, seeded):
    movie = db.scalar(select(Movie).where(Movie.title == SPARSE_MOVIE_TITLE))
    detail = client.get(f"/api/movies/{movie.id}").json()
    assert (detail["tmdb_id"], detail["poster_url"], detail["overview"], detail["release_date"], detail["runtime_minutes"]) == (
        None, None, None, None, None)
    assert detail["genres"] == []
    shows = client.get(f"/api/movies/{movie.id}/showtimes").json()
    assert sorted((s["theater"]["name"], s["price"] and s["price"]["min_price"]) for s in shows) == [
        ("Grandin Theatre", None), ("The Lyric Theatre", 9.0)]


def test_demo_user_has_saves_alerts_and_orders_in_every_state(client, seeded):
    headers, event = seeded["headers"], seeded["event"]
    saved = client.get("/api/watchlist", headers=headers).json()
    saved_ids = {i["event"]["id"] for i in saved if i["event"]} | {i["movie"]["title"] for i in saved if i["movie"]}
    assert {event("multi-seller"), event("time-tba"), SPARSE_MOVIE_TITLE} <= saved_ids

    alerts = {a["event_id"]: a for a in client.get("/api/alerts", headers=headers).json() if a["event_id"]}
    drop, late, tba = alerts[event("price-drop")], alerts[event("late-night")], alerts[event("time-tba")]
    assert drop["triggered_price"]["min_price"] == 38.0
    assert (late["is_active"], late["triggered_at"]) == (True, None)
    assert (tba["is_active"], tba["triggered_at"]) == (False, None)

    orders = {o["item_name"]: o for o in client.get("/api/orders", headers=headers).json()}
    assert (orders["Demo: Three Sellers, One Night"]["status"], orders["Demo: Three Sellers, One Night"]["total_price"]) == (
        "confirmed", 65.0)
    assert orders["Demo: Midnight Showcase"]["status"] == "cancelled"
