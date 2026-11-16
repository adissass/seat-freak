import pytest
from sqlalchemy import select

from backend.config import get_settings
from backend.models import current_listings


@pytest.mark.parametrize(("timezone", "time_tba"), [
    ("America/Los_Angeles", False), ("America/New_York", True), (None, True),
])
def test_event_time_context_survives_discovery_saved_items_and_orders(client, db, headers, catalog, timezone, time_tba):
    event = catalog["concert"]
    event.timezone, event.time_tba = timezone, time_tba
    db.flush()
    summary = next(row for row in client.get("/api/events").json()["items"] if row["id"] == event.id)
    detail = client.get(f"/api/events/{event.id}").json()
    saved = client.post("/api/watchlist", headers=headers, json={"event_id": event.id})
    assert saved.status_code == 201
    listing = db.scalar(select(current_listings.c.id).where(current_listings.c.event_id == event.id).limit(1))
    order = client.post("/api/orders", headers=headers, json={"listing_id": listing, "quantity": 1})
    assert order.status_code == 201
    history = client.get("/api/orders", headers=headers).json()
    for row in (summary, detail, saved.json()["event"], order.json(), history[0]):
        assert (row["timezone"], row["time_tba"]) == (timezone, time_tba)


def test_showtime_and_receipt_expose_the_configured_time_interpretation(client, db, headers, catalog, monkeypatch):
    monkeypatch.setattr(get_settings(), "local_timezone", "America/Chicago")
    show = catalog["near_late"]
    rows = client.get(f"/api/movies/{catalog['movie'].id}/showtimes").json()
    assert rows and all(row["timezone"] == "America/Chicago" for row in rows)
    listing = db.scalar(select(current_listings.c.id).where(current_listings.c.showtime_id == show.id))
    response = client.post("/api/orders", headers=headers, json={"listing_id": listing, "quantity": 1})
    assert response.status_code == 201
    assert (response.json()["timezone"], response.json()["time_tba"]) == ("America/Chicago", False)


def test_openapi_describes_additive_temporal_fields(client):
    models = client.get("/api/openapi.json").json()["components"]["schemas"]
    assert "timezone" in models["EventSummary"]["properties"]
    assert models["ShowtimeOut"]["properties"]["timezone"]["type"] == "string"
    assert models["OrderOut"]["properties"]["time_tba"]["type"] == "boolean"
