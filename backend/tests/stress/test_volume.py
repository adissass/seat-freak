import statistics
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event as sa_event
from sqlalchemy import func, select

from backend.clients.types import EventData, PerformerData, PriceData, VenueData
from backend.models import Event, EventSource, Performer, TicketListing, Venue
from backend.services.queries import search_events
from backend.tests.test_sync import FakeEventSource, make_clients, run
from database.seeds.bulk import generate

SYNC_EVENTS = 3000


def synthetic_events(source: str, n: int) -> list[EventData]:
    start = datetime.now(UTC) + timedelta(days=1)
    return [
        EventData(
            source=source, external_id=f"{source}-{i}", name=f"Artist {i % 400} Live {i}",
            starts_at=start + timedelta(hours=i * 3),
            venue=VenueData(f"{source}-v{i % 100}", f"Venue {i % 100}", f"City {i % 10}", "VA",
                            latitude=Decimal(f"37.{i % 100:02d}"), longitude=Decimal(f"-80.{i % 100:02d}")),
            category="Music", subcategory=f"Genre {i % 7}",
            performers=[PerformerData(f"{source}-p{i % 400}", f"Artist {i % 400}")],
            price=PriceData(Decimal(10 + i % 90), Decimal(100 + i % 90)),
        )
        for i in range(n)
    ]


def test_sync_of_thousands_of_events_is_fast_and_idempotent(db, session_factory):
    source = FakeEventSource("ticketmaster", synthetic_events("ticketmaster", SYNC_EVENTS))
    started = time.perf_counter()
    result = run(session_factory, make_clients(source), include_movies=False)
    first_run = time.perf_counter() - started
    assert result["ticketmaster"].items == SYNC_EVENTS
    counts = {m.__name__: db.scalar(select(func.count()).select_from(m)) for m in (Event, Venue, Performer, EventSource, TicketListing)}
    assert counts == {"Event": SYNC_EVENTS, "Venue": 100, "Performer": 400, "EventSource": SYNC_EVENTS, "TicketListing": SYNC_EVENTS}

    started = time.perf_counter()
    run(session_factory, make_clients(source), include_movies=False, force=True)
    second_run = time.perf_counter() - started
    assert {m.__name__: db.scalar(select(func.count()).select_from(m)) for m in (Event, Venue, Performer, EventSource, TicketListing)} == counts
    print(f"\nsync {SYNC_EVENTS} events: first {first_run:.1f}s, re-sync {second_run:.1f}s")
    assert first_run < 90 and second_run < 90


@pytest.fixture
def bulk(db):
    counts = generate(db, events=10_000)
    assert counts["events"] >= 10_000
    return counts


def p95(samples: list[float]) -> float:
    return statistics.quantiles(samples, n=20)[-1]


@pytest.mark.parametrize(("path", "params"), [
    ("/api/events", {}),
    ("/api/events", {"city": "Roanoke", "sort": "price"}),
    ("/api/events", {"category": "Music", "max_price": 40}),
    ("/api/events", {"q": "Festival", "sort": "price", "order": "desc"}),
    ("/api/cheapest/events/{id}", {}),
    ("/api/events/{id}", {}),
])
def test_endpoints_stay_fast_with_10k_events(client, db, bulk, path, params):
    event_id = db.scalar(select(Event.id).where(Event.name == "Live 5000"))
    url = path.format(id=event_id)
    client.get(url, params=params)
    samples = []
    for _ in range(25):
        started = time.perf_counter()
        assert client.get(url, params=params).status_code == 200
        samples.append((time.perf_counter() - started) * 1000)
    print(f"\n{url} {params}: p50 {statistics.median(samples):.1f}ms p95 {p95(samples):.1f}ms")
    assert statistics.median(samples) < 150
    assert p95(samples) < 500


def plan_nodes(plan: dict):
    yield plan
    for child in plan.get("Plans", []):
        yield from plan_nodes(child)


def test_search_uses_date_and_listing_indexes(db, bulk):
    captured = []

    def capture(conn, cursor, statement, params, context, executemany):
        captured.append((statement, params))

    sa_event.listen(db.get_bind(), "before_cursor_execute", capture)
    try:
        search_events(db, q=None, city=None, state=None, start=datetime.now(UTC), end=datetime.now(UTC) + timedelta(days=7),
                      category=None, max_price=None, sort="date", order="asc", limit=20, offset=0)
    finally:
        sa_event.remove(db.get_bind(), "before_cursor_execute", capture)
    statement, params = captured[-1]
    plan = db.connection().exec_driver_sql(f"EXPLAIN (FORMAT JSON) {statement}", params).scalar_one()
    indexes = {node.get("Index Name") for node in plan_nodes(plan[0]["Plan"])}
    assert {"ix_events_starts_at", "ix_ticket_listings_event_history"} <= indexes
    assert not any(n["Node Type"] == "Seq Scan" and n.get("Relation Name") in {"events", "ticket_listings"}
                   for n in plan_nodes(plan[0]["Plan"]))
