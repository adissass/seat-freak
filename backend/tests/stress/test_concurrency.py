import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text, update

from backend.api.movies import get_movie_client
from backend.clients.types import MovieData
from backend.main import app
from backend.models import Event, EventSource, Movie, Order, PriceAlert, SavedItem, TicketListing, User
from backend.services.alerts import evaluate_alerts
from backend.services.tokens import create_access_token
from backend.sync.runner import sync_area
from backend.tests import factories
from backend.tests.test_sync import AREA, SETTINGS, FakeEventSource, make_clients, sg_event, tm_event

WORKERS = 20


def hammer(fn, n: int = WORKERS) -> Counter:
    barrier = threading.Barrier(n)

    def call(i):
        barrier.wait()
        return fn(i)

    with ThreadPoolExecutor(n) as pool:
        return Counter(pool.map(call, range(n)))


@pytest.fixture
def world(committed):
    now = datetime.now(UTC)
    with committed() as db:
        user = factories.user(db, "racer@example.com")
        venue = factories.venue(db, "Moss Arts Center", "Blacksburg", "24061", 37.23, -80.41)
        event = factories.event(db, "Race Night", venue, now + timedelta(days=3))
        listing = factories.listing(db, event, "seed", "25.00")
        db.commit()
        return {"headers": {"Authorization": f"Bearer {create_access_token(user.id)}"}, "user_id": user.id,
                "event_id": event.id, "listing_id": listing.id}


def count(factory, *where_model) -> int:
    model, *where = where_model
    with factory() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def test_simultaneous_watchlist_adds_keep_one_row(live, world):
    statuses = hammer(lambda _: live.http.post("/api/watchlist", headers=world["headers"], json={"event_id": world["event_id"]}).status_code)
    assert statuses == Counter({201: 1, 409: WORKERS - 1})
    assert count(live.factory, SavedItem) == 1


def test_simultaneous_alerts_keep_one_row(live, world):
    body = {"event_id": world["event_id"], "target_price": 30}
    statuses = hammer(lambda _: live.http.post("/api/alerts", headers=world["headers"], json=body).status_code)
    assert statuses == Counter({201: 1, 409: WORKERS - 1})
    with live.factory() as db:
        alert = db.scalar(select(PriceAlert))
        assert alert.triggered_listing_id == world["listing_id"]


def test_simultaneous_orders_each_succeed_exactly_once(live, world):
    statuses = hammer(lambda i: live.http.post("/api/orders", headers=world["headers"],
                                               json={"listing_id": world["listing_id"], "quantity": 1 + i % 3}).status_code)
    assert statuses == Counter({201: WORKERS})
    with live.factory() as db:
        assert db.scalar(select(func.count(Order.id))) == WORKERS
        assert db.scalar(select(func.sum(Order.quantity))) == sum(1 + i % 3 for i in range(WORKERS))
        assert db.scalar(select(func.count(TicketListing.id))) == 1


def test_simultaneous_retries_with_one_idempotency_key_create_one_order(live, world):
    headers = world["headers"] | {"Idempotency-Key": "double-click"}

    def submit(_):
        response = live.http.post("/api/orders", headers=headers, json={"listing_id": world["listing_id"], "quantity": 2})
        return response.status_code, response.json()["id"]

    results = hammer(submit)
    assert Counter(status for status, _ in results.elements()) == Counter({201: 1, 200: WORKERS - 1})
    assert len({order_id for _, order_id in results}) == 1
    assert count(live.factory, Order) == 1


def test_concurrent_key_reuse_with_different_quantities_conflicts(live, world):
    headers = {**world["headers"], "Idempotency-Key": "concurrent-conflicting-purchase"}
    responses = hammer(lambda i: live.http.post("/api/orders", headers=headers,
                                               json={"listing_id": world["listing_id"], "quantity": 1 + i % 2}))
    assert Counter(r.status_code for r in responses.elements()) == Counter({201: 1, 200: WORKERS // 2 - 1, 409: WORKERS // 2})
    assert len({r.json()["id"] for r in responses.elements() if r.status_code != 409}) == 1
    assert count(live.factory, Order) == 1


def test_different_keys_represent_distinct_concurrent_purchases(live, world):
    statuses = hammer(lambda i: live.http.post("/api/orders", headers={**world["headers"], "Idempotency-Key": f"purchase-{i}"},
                                               json={"listing_id": world["listing_id"], "quantity": 1}).status_code)
    assert statuses == Counter({201: WORKERS})
    assert count(live.factory, Order) == WORKERS


def test_simultaneous_registrations_with_one_email(live):
    body = {"email": "same@example.com", "password": "password123", "display_name": "Same"}
    statuses = hammer(lambda _: live.http.post("/api/auth/register", json=body).status_code, n=10)
    assert statuses == Counter({201: 1, 409: 9})
    assert count(live.factory, User) == 1


def test_simultaneous_movie_search_fallbacks_cache_one_movie(live):
    class SlowTMDB:
        configured = True

        def search(self, query, page=1):
            time.sleep(0.2)
            return [MovieData(tmdb_id=603, title="The Matrix")]

    app.dependency_overrides[get_movie_client] = lambda: SlowTMDB()
    responses = hammer(lambda _: live.http.get("/api/movies", params={"q": "matrix"}), n=10)
    assert {r.status_code for r in responses} == {200}
    assert {r.json()["total"] for r in responses} == {1}
    assert count(live.factory, Movie) == 1


class SlowSource(FakeEventSource):
    """Keeps its sync transaction open after writing the event, widening the race window."""

    def fetch_events(self, area, start, end):
        time.sleep(0.05)

        def slow():
            yield from self.events
            time.sleep(0.5)

        return slow()


def test_concurrent_syncs_from_two_sources_do_not_duplicate_events(committed):
    def sync(source):
        sync_area(committed, make_clients(source), SETTINGS, AREA, include_movies=False)

    sources = [SlowSource("ticketmaster", [tm_event()]), SlowSource("seatgeek", [sg_event()])]
    threads = [threading.Thread(target=sync, args=(s,)) for s in sources]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert count(committed, Event) == 1
    assert count(committed, EventSource) == 2


def waiting_for_lock(factory, pid: int) -> bool:
    with factory() as probe:
        return bool(probe.scalar(text("SELECT wait_event_type = 'Lock' FROM pg_stat_activity WHERE pid = :pid"), {"pid": pid}))


def wait_until_blocked(factory, pid: int) -> None:
    assert any(waiting_for_lock(factory, pid) or time.sleep(0.02) for _ in range(500)), "evaluation never waited for the pause"


def test_pause_committed_during_alert_evaluation_wins(committed, world):
    with committed() as db:
        alert = PriceAlert(user_id=world["user_id"], event_id=world["event_id"], target_price=30)
        db.add(alert)
        db.commit()
        alert_id = alert.id
    with committed() as pauser, committed() as evaluator:
        pauser.execute(update(PriceAlert).where(PriceAlert.id == alert_id).values(is_active=False))
        pid = evaluator.scalar(text("SELECT pg_backend_pid()"))
        triggered: list[int] = []

        def evaluate():
            triggered.extend(evaluate_alerts(evaluator))
            evaluator.commit()

        thread = threading.Thread(target=evaluate)
        thread.start()
        wait_until_blocked(committed, pid)
        pauser.commit()
        thread.join(timeout=10)
    assert triggered == []
    with committed() as db:
        alert = db.get(PriceAlert, alert_id)
        assert (alert.is_active, alert.triggered_at, alert.triggered_listing_id) == (False, None, None)
