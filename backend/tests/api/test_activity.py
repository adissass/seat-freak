from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from backend.api import admin as admin_api
from backend.clients.types import Area
from backend.main import app
from backend.models import Event, EventSource, Order, PriceAlert, SavedItem, TicketListing, current_listings
from backend.services.alerts import evaluate_alerts
from backend.tests import factories
from backend.tests.api.conftest import auth
from backend.tests.test_sync import FakeEventSource, make_clients, run, tm_event


@pytest.fixture
def stranger(db):
    return auth(factories.user(db, "stranger@example.com"))


@pytest.fixture
def sync_calls():
    calls: list[tuple] = []
    app.dependency_overrides[admin_api.get_sync_runner] = lambda: lambda *args: calls.append(args)
    yield calls
    app.dependency_overrides.pop(admin_api.get_sync_runner, None)


def current_listing(db, event):
    return db.scalars(select(TicketListing).where(TicketListing.event_id == event.id, TicketListing.source_code == "seed")
                      .order_by(TicketListing.fetched_at.desc())).first()


@pytest.mark.parametrize(("method", "path"), [
    ("get", "/api/watchlist"), ("post", "/api/watchlist"), ("delete", "/api/watchlist/1"),
    ("get", "/api/alerts"), ("post", "/api/alerts"), ("post", "/api/alerts/1/reset"),
    ("post", "/api/alerts/1/pause"), ("post", "/api/alerts/1/resume"), ("delete", "/api/alerts/1"),
    ("get", "/api/orders"), ("post", "/api/orders"), ("post", "/api/orders/1/cancel"), ("post", "/api/admin/sync"), ("get", "/api/admin/sync-runs"),
])
def test_everything_personal_requires_auth(client, method, path):
    assert client.request(method, path, json={}).status_code == 401


class TestWatchlist:
    def test_add_list_and_remove(self, client, headers, catalog):
        saved_event = client.post("/api/watchlist", headers=headers, json={"event_id": catalog["concert"].id})
        saved_movie = client.post("/api/watchlist", headers=headers, json={"movie_id": catalog["movie"].id})
        assert saved_event.status_code == saved_movie.status_code == 201
        assert saved_event.json()["event"]["cheapest_price"] == 32.5
        assert saved_movie.json()["movie"]["genres"][0]["name"] == "Action"
        assert {i["item_type"] for i in client.get("/api/watchlist", headers=headers).json()} == {"event", "movie"}
        assert client.delete(f"/api/watchlist/{saved_event.json()['id']}", headers=headers).status_code == 204
        assert len(client.get("/api/watchlist", headers=headers).json()) == 1

    @pytest.mark.parametrize(("body", "status"), [
        ({}, 422), ({"event_id": 1, "movie_id": 1}, 422), ({"event_id": 999999}, 404), ({"movie_id": 999999}, 404),
        ({"event_id": 0}, 422), ({"event_id": -1}, 422), ({"event_id": "abc"}, 422),
    ])
    def test_validation(self, client, headers, catalog, body, status):
        assert client.post("/api/watchlist", headers=headers, json=body).status_code == status

    def test_duplicates_conflict(self, client, headers, catalog):
        client.post("/api/watchlist", headers=headers, json={"event_id": catalog["concert"].id})
        assert client.post("/api/watchlist", headers=headers, json={"event_id": catalog["concert"].id}).status_code == 409

    def test_other_users_cannot_see_or_delete(self, client, headers, stranger, catalog, db):
        item = client.post("/api/watchlist", headers=headers, json={"event_id": catalog["concert"].id}).json()
        assert client.delete(f"/api/watchlist/{item['id']}", headers=stranger).status_code == 404
        assert client.get("/api/watchlist", headers=stranger).json() == []
        assert client.delete("/api/watchlist/999999", headers=headers).status_code == 404
        assert db.get(SavedItem, item["id"]) is not None


class TestAlerts:
    def test_alert_below_current_price_triggers_immediately(self, client, headers, catalog):
        body = client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 33}).json()
        assert body["triggered_at"] is not None and body["triggered_price"]["min_price"] == 32.5

    def test_target_equal_to_price_triggers(self, client, headers, catalog):
        body = client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 32.5}).json()
        assert body["triggered_price"]["min_price"] == 32.5

    def test_movie_alert_uses_cheapest_upcoming_showtime(self, client, headers, catalog):
        body = client.post("/api/alerts", headers=headers, json={"movie_id": catalog["movie"].id, "target_price": 10}).json()
        assert body["triggered_price"]["min_price"] == 9.0 and body["item_name"] == "Inception"

    def test_past_events_and_other_currencies_do_not_trigger(self, client, headers, catalog):
        past = client.post("/api/alerts", headers=headers, json={"event_id": catalog["past"].id, "target_price": 100}).json()
        cad = client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 100, "currency": "CAD"}).json()
        assert past["triggered_at"] is None and cad["triggered_at"] is None

    def test_creating_an_alert_does_not_fire_other_users_alerts(self, client, headers, catalog, db, user):
        other = factories.user(db, "other@example.com")
        theirs = PriceAlert(user_id=other.id, event_id=catalog["game"].id, target_price=100)
        db.add(theirs)
        db.flush()
        client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 50})
        db.refresh(theirs)
        assert theirs.triggered_at is None

    def test_list_filter_reset_and_delete(self, client, db, headers, catalog):
        pending = client.post("/api/alerts", headers=headers, json={"event_id": catalog["game"].id, "target_price": 10}).json()
        fired = client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 50}).json()
        assert pending["triggered_at"] is None and fired["triggered_at"] is not None
        assert [a["id"] for a in client.get("/api/alerts", headers=headers, params={"triggered": True}).json()] == [fired["id"]]
        assert [a["id"] for a in client.get("/api/alerts", headers=headers, params={"triggered": False}).json()] == [pending["id"]]
        assert client.delete(f"/api/alerts/{pending['id']}", headers=headers).status_code == 204
        assert [a["id"] for a in client.get("/api/alerts", headers=headers).json()] == [fired["id"]]

    def test_reset_rechecks_the_current_price(self, client, db, headers, catalog, now):
        fired = client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 50}).json()
        db.get(PriceAlert, fired["id"]).triggered_at = fired_at = now - timedelta(days=1)
        db.flush()
        again = client.post(f"/api/alerts/{fired['id']}/reset", headers=headers).json()
        assert again["triggered_price"]["min_price"] == 32.5 and again["is_active"]
        assert datetime.fromisoformat(again["triggered_at"]) > fired_at

    def test_reset_rearms_when_price_is_above_target(self, client, db, headers, catalog):
        alert = client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 50}).json()
        db.get(PriceAlert, alert["id"]).target_price = 10
        db.flush()
        reset = client.post(f"/api/alerts/{alert['id']}/reset", headers=headers).json()
        assert reset["triggered_at"] is None and reset["triggered_price"] is None and reset["is_active"]
        assert db.get(PriceAlert, alert["id"]).triggered_listing_id is None

    def test_paused_alerts_do_not_trigger_until_resumed(self, client, db, headers, catalog):
        alert = client.post("/api/alerts", headers=headers, json={"event_id": catalog["game"].id, "target_price": 10}).json()
        paused = client.post(f"/api/alerts/{alert['id']}/pause", headers=headers).json()
        assert paused["is_active"] is False and paused["triggered_at"] is None
        db.get(PriceAlert, alert["id"]).target_price = 1000
        db.flush()
        assert evaluate_alerts(db) == []
        resumed = client.post(f"/api/alerts/{alert['id']}/resume", headers=headers).json()
        assert resumed["is_active"] and resumed["triggered_at"] is not None

    def test_pausing_a_triggered_alert_keeps_its_trigger(self, client, headers, catalog):
        fired = client.post("/api/alerts", headers=headers, json={"event_id": catalog["concert"].id, "target_price": 50}).json()
        paused = client.post(f"/api/alerts/{fired['id']}/pause", headers=headers).json()
        assert paused["is_active"] is False and paused["triggered_at"] == fired["triggered_at"]

    @pytest.mark.parametrize(("extra", "status"), [
        ({"target_price": 0}, 422), ({"target_price": -1}, 422), ({"target_price": 1.005}, 422),
        ({"target_price": 100_000_000}, 422), ({"target_price": 99_999_999.99}, 201),
        ({"target_price": 0.01}, 201), ({"target_price": 5, "currency": "usd"}, 422), ({"target_price": 5, "currency": "EURO"}, 422),
        ({}, 422),
    ])
    def test_validation(self, client, headers, catalog, extra, status):
        assert client.post("/api/alerts", headers=headers, json={"event_id": catalog["game"].id, **extra}).status_code == status

    def test_one_alert_per_item(self, client, headers, catalog):
        assert client.post("/api/alerts", headers=headers, json={"event_id": catalog["game"].id, "target_price": 5}).status_code == 201
        assert client.post("/api/alerts", headers=headers, json={"event_id": catalog["game"].id, "target_price": 9}).status_code == 409

    def test_other_users_cannot_touch_alerts(self, client, headers, stranger, catalog):
        alert = client.post("/api/alerts", headers=headers, json={"event_id": catalog["game"].id, "target_price": 5}).json()
        for action in ("reset", "pause", "resume"):
            assert client.post(f"/api/alerts/{alert['id']}/{action}", headers=stranger).status_code == 404
        assert client.delete(f"/api/alerts/{alert['id']}", headers=stranger).status_code == 404
        assert client.get("/api/alerts", headers=stranger).json() == []
        assert client.post("/api/alerts", headers=headers, json={"movie_id": 999999, "target_price": 5}).status_code == 404


class TestOrders:
    def test_create_and_list_orders(self, client, db, headers, catalog):
        listing = current_listing(db, catalog["concert"])
        body = client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 3}).json()
        assert body["unit_price"] == 32.5 and body["total_price"] == 97.5 and body["status"] == "confirmed"
        show_listing = db.scalar(select(TicketListing).where(TicketListing.showtime_id == catalog["near_late"].id))
        show = client.post("/api/orders", headers=headers, json={"listing_id": show_listing.id, "quantity": 10}).json()
        assert show["item_type"] == "showtime" and "The Lyric Theatre" in show["item_name"] and show["total_price"] == 90.0
        assert len(client.get("/api/orders", headers=headers).json()) == 2

    def test_rejects_stale_listings_past_or_cancelled_events(self, client, db, headers, catalog, now):
        stale = db.scalars(select(TicketListing).where(TicketListing.event_id == catalog["concert"].id).order_by(TicketListing.fetched_at)).first()
        assert client.post("/api/orders", headers=headers, json={"listing_id": stale.id, "quantity": 1}).status_code == 404
        assert client.post("/api/orders", headers=headers, json={"listing_id": catalog["past_listing"].id, "quantity": 1}).status_code == 409
        catalog["game"].status = "cancelled"
        db.flush()
        game_listing = current_listing(db, catalog["game"])
        assert client.post("/api/orders", headers=headers, json={"listing_id": game_listing.id, "quantity": 1}).status_code == 409

    def test_checkout_follows_the_reconciled_event_status(self, client, db, session_factory, headers):
        source = FakeEventSource("ticketmaster", [tm_event()])
        run(session_factory, make_clients(source), include_movies=False)

        def order_after(status):
            source.events = [tm_event(status=status)]
            run(session_factory, make_clients(source), include_movies=False, force=True)
            db.expire_all()
            listing = db.scalar(select(current_listings.c.id).where(current_listings.c.event_id == db.scalar(select(Event.id))))
            return client.post("/api/orders", headers=headers, json={"listing_id": listing, "quantity": 1}).status_code

        assert [order_after(s) for s in ("cancelled", "scheduled")] == [409, 201]

    @pytest.mark.parametrize("sale_status", ["offsale", "soldout", "cancelled"])
    def test_seller_that_stopped_selling_cannot_be_ordered(self, client, db, session_factory, headers, sale_status):
        source = FakeEventSource("ticketmaster", [tm_event()])
        run(session_factory, make_clients(source), include_movies=False)
        listing = db.scalar(select(current_listings.c.id))
        source.events = [tm_event(sale_status=sale_status, price=None)]
        run(session_factory, make_clients(source), include_movies=False, force=True)
        db.expire_all()
        assert db.scalar(select(current_listings.c.id)) == listing
        response = client.post("/api/orders", headers=headers, json={"listing_id": listing, "quantity": 1})
        assert response.status_code == 409
        assert response.json() == {"detail": "This seller is no longer selling tickets for this event"}
        assert db.scalar(select(Order.id)) is None

    def test_another_seller_of_the_same_event_can_still_be_ordered(self, client, db, headers, catalog):
        concert = catalog["concert"]
        db.add_all([EventSource(event_id=concert.id, source_code="ticketmaster", external_id="tm-c", sale_status="offsale"),
                    EventSource(event_id=concert.id, source_code="seed", external_id="seed-c", sale_status="onsale")])
        db.flush()
        by_source = {row.source_code: row.id for row in db.execute(
            select(current_listings.c.source_code, current_listings.c.id).where(current_listings.c.event_id == concert.id))}
        order = lambda source: client.post("/api/orders", headers=headers, json={"listing_id": by_source[source], "quantity": 1})
        assert order("ticketmaster").status_code == 409
        assert order("seed").status_code == 201

    @pytest.mark.parametrize("sale_status", ["onsale", "unknown"])
    def test_onsale_and_unknown_sellers_can_be_ordered(self, client, db, headers, catalog, sale_status):
        game = catalog["game"]
        db.add(EventSource(event_id=game.id, source_code="seed", external_id="seed-g", sale_status=sale_status))
        db.flush()
        listing = current_listing(db, game)
        assert client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 1}).status_code == 201

    def test_seller_is_available_while_any_of_its_links_is(self, client, db, headers, catalog):
        game = catalog["game"]
        db.add_all([EventSource(event_id=game.id, source_code="seed", external_id="seed-old", sale_status="cancelled"),
                    EventSource(event_id=game.id, source_code="seed", external_id="seed-new", sale_status="onsale")])
        db.flush()
        listing = current_listing(db, game)
        assert client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 1}).status_code == 201

    def test_time_tba_event_today_can_be_ordered_and_alerted(self, client, db, headers, catalog, now):
        midnight = now.replace(hour=0, minute=0, second=0)
        tba = factories.event(db, "Hokies vs Cavaliers", catalog["moss"], midnight)
        tba.time_tba = True
        listing = factories.listing(db, tba, "seed", "20.00")
        assert client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 1}).status_code == 201
        alert = client.post("/api/alerts", headers=headers, json={"event_id": tba.id, "target_price": 25}).json()
        assert alert["triggered_at"] is not None

    def test_rejects_started_showtimes(self, client, db, headers, catalog, now):
        started = factories.showtime(db, catalog["lyric"], catalog["movie"], now - timedelta(minutes=1), "9.00")
        listing = db.scalar(select(TicketListing).where(TicketListing.showtime_id == started.id))
        assert client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 1}).status_code == 409

    @pytest.mark.parametrize(("quantity", "status"), [(0, 422), (-1, 422), (1, 201), (10, 201), (11, 422), (1.5, 422)])
    def test_quantity_bounds(self, client, db, headers, catalog, quantity, status):
        listing = current_listing(db, catalog["concert"])
        assert client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": quantity}).status_code == status

    def test_cancel_order(self, client, db, headers, stranger, catalog):
        listing = current_listing(db, catalog["concert"])
        order = client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 2}).json()
        assert client.post(f"/api/orders/{order['id']}/cancel", headers=stranger).status_code == 404
        cancelled = client.post(f"/api/orders/{order['id']}/cancel", headers=headers)
        assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
        assert client.post(f"/api/orders/{order['id']}/cancel", headers=headers).status_code == 409
        assert client.get("/api/orders", headers=headers).json()[0]["status"] == "cancelled"
        assert client.post("/api/orders/999999/cancel", headers=headers).status_code == 404

    def test_orders_cannot_be_cancelled_once_started(self, client, db, headers, user, catalog, now):
        event_order = Order(user_id=user.id, listing_id=catalog["past_listing"].id, quantity=1, unit_price=5, currency="USD")
        started = factories.showtime(db, catalog["lyric"], catalog["movie"], now - timedelta(minutes=1), "9.00")
        show_listing = db.scalar(select(TicketListing).where(TicketListing.showtime_id == started.id))
        show_order = Order(user_id=user.id, listing_id=show_listing.id, quantity=1, unit_price=9, currency="USD")
        db.add_all([event_order, show_order])
        db.flush()
        for order in (event_order, show_order):
            assert client.post(f"/api/orders/{order.id}/cancel", headers=headers).status_code == 409

    def test_orders_for_cancelled_events_can_be_cancelled(self, client, db, headers, catalog):
        listing = current_listing(db, catalog["game"])
        order = client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 1}).json()
        catalog["game"].status = "cancelled"
        db.flush()
        assert client.post(f"/api/orders/{order['id']}/cancel", headers=headers).json()["status"] == "cancelled"

    def test_users_only_see_their_own_orders(self, client, db, headers, stranger, catalog):
        listing = current_listing(db, catalog["concert"])
        client.post("/api/orders", headers=headers, json={"listing_id": listing.id, "quantity": 1})
        assert client.get("/api/orders", headers=stranger).json() == []
        assert db.scalar(select(Order.id)) is not None


class TestAdmin:
    def test_sync_requires_admin(self, client, headers, sync_calls):
        assert client.post("/api/admin/sync", headers=headers, json={}).status_code == 403
        assert client.get("/api/admin/sync-runs", headers=headers).status_code == 403
        assert sync_calls == []

    def test_admin_triggers_background_sync(self, client, admin, sync_calls):
        response = client.post("/api/admin/sync", headers=auth(admin), json={"city": "Richmond", "state": "VA", "force": True, "movies": False})
        assert response.status_code == 202 and response.json()["area"] == "Richmond, VA"
        area, force, events, movies = sync_calls[0]
        assert (area.city, area.has_coordinates, force, events, movies) == ("Richmond", False, True, True, False)

    def test_default_area_uses_configured_coordinates(self, client, admin, sync_calls):
        client.post("/api/admin/sync", headers=auth(admin), json={})
        assert sync_calls[0][0].label == "Blacksburg, VA" and sync_calls[0][0].has_coordinates

    @pytest.mark.parametrize("body", [{"latitude": 91}, {"longitude": -181}, {"radius_miles": 0}, {"radius_miles": 301},
                                      {"city": ""}, {"city": "x" * 101}, {"city": "a\x00b"}])
    def test_sync_validation(self, client, admin, sync_calls, body):
        assert client.post("/api/admin/sync", headers=auth(admin), json=body).status_code == 422

    def test_lists_sync_runs(self, client, admin, db):
        from backend.models import SyncRun

        db.add(SyncRun(source_code="tmdb", area="Blacksburg, VA", status="ok"))
        db.flush()
        runs = client.get("/api/admin/sync-runs", headers=auth(admin), params={"limit": 1}).json()
        assert [r["source_code"] for r in runs] == ["tmdb"]

    def test_default_runner_builds_clients_and_closes_them(self, monkeypatch):
        calls = []

        class Clients:
            def close(self):
                calls.append("closed")

        monkeypatch.setattr(admin_api, "build_clients", lambda settings: Clients())
        monkeypatch.setattr(admin_api, "sync_area", lambda *args, **kwargs: calls.append(kwargs))
        runner = admin_api.get_sync_runner()
        runner(Area("Roanoke", "VA"), True, False, True)
        assert calls == [{"force": True, "include_events": False, "include_movies": True}, "closed"]
