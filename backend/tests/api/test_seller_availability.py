"""Issue #21: a seller that stopped selling keeps its history but is never offered, alerted on or ordered."""

import pytest
from sqlalchemy import select, update

from backend.models import Event, EventSource, PriceAlert, TicketListing, available_listings, current_listings
from backend.models.events import SALE_STATUSES, UNAVAILABLE_SALE_STATUSES
from backend.services.alerts import evaluate_alerts
from backend.tests.test_sync import FakeEventSource, make_clients, run, tm_event


def set_sale_status(db, event, source: str, status: str) -> None:
    if db.scalar(select(EventSource.id).where(EventSource.event_id == event.id, EventSource.source_code == source)):
        db.execute(update(EventSource).where(EventSource.event_id == event.id, EventSource.source_code == source)
                   .values(sale_status=status))
    else:
        db.add(EventSource(event_id=event.id, source_code=source, external_id=f"{source}-{event.id}", sale_status=status))
    db.flush()
    db.expire_all()


def search(client, **params) -> dict[str, dict]:
    return {e["name"]: e for e in client.get("/api/events", params=params).json()["items"]}


@pytest.mark.parametrize("status", sorted(SALE_STATUSES))
def test_view_and_python_policy_agree_for_every_sale_status(db, catalog, status):
    set_sale_status(db, catalog["game"], "seed", status)
    listed = db.scalar(select(available_listings.c.id).where(available_listings.c.event_id == catalog["game"].id))
    assert (listed is not None) == (status not in UNAVAILABLE_SALE_STATUSES)


@pytest.mark.parametrize("status", sorted(UNAVAILABLE_SALE_STATUSES))
def test_cheapest_moves_to_the_next_seller_that_is_still_selling(client, db, catalog, status):
    concert = catalog["concert"]
    assert search(client)["Hollow Pines Live"]["cheapest_price"] == 32.5
    set_sale_status(db, concert, "seed", status)

    summary = search(client)["Hollow Pines Live"]
    assert (summary["cheapest_price"], summary["cheapest_source"]) == (35.0, "ticketmaster")
    cheapest = client.get(f"/api/cheapest/events/{concert.id}").json()
    assert cheapest["cheapest"]["source"] == "ticketmaster"
    assert [p["source"] for p in cheapest["by_source"]] == ["ticketmaster"]
    assert "Hollow Pines Live" not in search(client, max_price=33)
    assert "Hollow Pines Live" in search(client, max_price=35)


def test_event_detail_keeps_the_unavailable_seller_and_its_history(client, db, catalog):
    concert = catalog["concert"]
    set_sale_status(db, concert, "seed", "soldout")
    set_sale_status(db, concert, "ticketmaster", "onsale")
    detail = client.get(f"/api/events/{concert.id}").json()
    sources = {s["source"]: s for s in detail["sources"]}
    assert (sources["seed"]["sale_status"], sources["seed"]["available"]) == ("soldout", False)
    assert sources["seed"]["current_price"]["min_price"] == 32.5
    assert sources["ticketmaster"]["available"] is True
    assert sorted(p["min_price"] for p in detail["price_history"] if p["source"] == "seed") == [32.5, 40.0]
    assert db.scalar(select(current_listings.c.id).where(current_listings.c.event_id == concert.id,
                                                         current_listings.c.source_code == "seed")) is not None


def test_event_with_no_seller_left_has_no_offer_rather_than_zero(client, db, catalog, headers):
    game = catalog["game"]
    set_sale_status(db, game, "seed", "offsale")
    summary = search(client)["Rails vs Sentinels"]
    assert summary["cheapest_price"] is None and summary["cheapest_source"] is None
    assert "Rails vs Sentinels" not in search(client, max_price=1000)
    assert client.get(f"/api/cheapest/events/{game.id}").json() == {
        "event_id": game.id, "event_name": "Rails vs Sentinels", "cheapest": None, "by_source": [],
    }
    by_price = [e["name"] for e in client.get("/api/events", params={"sort": "price"}).json()["items"]]
    assert by_price.index("Rails vs Sentinels") > by_price.index("Hollow Pines Live")
    alert = client.post("/api/alerts", headers=headers, json={"event_id": game.id, "target_price": 1000}).json()
    assert alert["triggered_at"] is None


def test_alerts_ignore_an_unavailable_sellers_price_and_use_the_next_one(client, db, catalog, headers):
    concert = catalog["concert"]
    set_sale_status(db, concert, "seed", "cancelled")
    below_next = client.post("/api/alerts", headers=headers, json={"event_id": concert.id, "target_price": 33}).json()
    assert below_next["triggered_at"] is None
    db.execute(update(PriceAlert).where(PriceAlert.id == below_next["id"]).values(target_price=36))
    assert evaluate_alerts(db) == [below_next["id"]]
    triggered = db.get(TicketListing, db.get(PriceAlert, below_next["id"]).triggered_listing_id)
    assert (triggered.source_code, float(triggered.min_price)) == ("ticketmaster", 35.0)


def test_a_seller_with_any_link_still_selling_stays_available(client, db, catalog):
    concert = catalog["concert"]
    db.add_all([EventSource(event_id=concert.id, source_code="seed", external_id="seed-old", sale_status="cancelled"),
                EventSource(event_id=concert.id, source_code="seed", external_id="seed-new", sale_status="unknown")])
    db.flush()
    db.expire_all()
    assert search(client)["Hollow Pines Live"]["cheapest_price"] == 32.5
    assert {s["source"]: s["available"] for s in client.get(f"/api/events/{concert.id}").json()["sources"]}["seed"] is True


def test_seller_stopping_without_a_new_price_drops_out_after_a_real_sync(client, db, session_factory):
    source = FakeEventSource("ticketmaster", [tm_event()])
    run(session_factory, make_clients(source), include_movies=False)
    event = db.scalar(select(Event))
    assert search(client)[event.name]["cheapest_price"] == 25.0
    source.events = [tm_event(sale_status="soldout", price=None)]
    run(session_factory, make_clients(source), include_movies=False, force=True)
    db.expire_all()
    assert search(client)[event.name]["cheapest_price"] is None
    assert client.get(f"/api/cheapest/events/{event.id}").json()["cheapest"] is None
    assert len(client.get(f"/api/events/{event.id}").json()["price_history"]) == 1


def test_showtime_prices_are_unaffected(client, catalog):
    body = client.get(f"/api/cheapest/movies/{catalog['movie'].id}").json()
    assert body["cheapest"]["price"]["min_price"] == 9.0
