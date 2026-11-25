from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from backend.db import Base
from backend.models import Event, Order, PriceAlert, Showtime, Source, TicketListing, User
from database.seeds import seed as seed_module
from database.seeds.seed import TZ, seed, seed_ticket_price


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    monkeypatch.setattr(seed_module, "hash_password", lambda password: f"hashed:{password}")


def table_counts(db) -> dict[str, int]:
    return {t.name: db.scalar(select(func.count()).select_from(t)) for t in Base.metadata.sorted_tables}


def test_seed_loads_a_consistent_demo_dataset(db):
    counts = seed(db)
    assert counts["events"] + counts["scenario_events"] + counts["booking_events"] == db.scalar(select(func.count(Event.id))) == 14 + 7 + 4
    assert counts["users"] == 6 and counts["theaters"] == 3
    assert counts["showtimes"] + counts["scenario_showtimes"] + counts["booking_showtimes"] == db.scalar(select(func.count(Showtime.id)))
    assert counts["alerts_triggered"] == db.scalar(select(func.count(PriceAlert.id)).where(PriceAlert.triggered_at.is_not(None)))
    sources = set(db.scalars(select(TicketListing.source_code).distinct()))
    assert sources == {"seed", "demo-seller-a", "demo-seller-b"}
    assert db.scalars(select(Source.kind).where(Source.code.in_(sources)).distinct()).all() == ["internal"]
    admin = db.scalar(select(User).where(User.email == "admin@example.com"))
    assert admin.is_admin
    assert db.scalar(select(func.min(Order.unit_price))) >= 0


@pytest.fixture
def patched_session(monkeypatch, session_factory):
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)


def test_reset_twice_produces_identical_counts(db, patched_session, capsys):
    seed_module.run(reset_first=True)
    first = table_counts(db)
    seed_module.run(reset_first=True)
    assert table_counts(db) == first
    assert "Seeded: users=6" in capsys.readouterr().out


def test_run_without_reset_refuses_to_duplicate(db, patched_session, capsys):
    seed_module.run()
    before = table_counts(db)
    seed_module.run()
    assert table_counts(db) == before
    assert "already has data" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("theater", "fmt", "hour", "minute", "price"),
    [
        ("lyric", "standard", 15, 59, "7.00"),
        ("lyric", "standard", 16, 0, "9.00"),
        ("regal-nrv", "imax", 13, 15, "16.50"),
        ("regal-nrv", "3d", 21, 45, "16.50"),
    ],
)
def test_movie_seed_prices_by_theater_format_and_matinee(theater, fmt, hour, minute, price):
    starts = datetime(2026, 11, 12, hour, minute, tzinfo=TZ)
    assert seed_ticket_price(theater, fmt, starts) == Decimal(price)


def test_evaluate_alerts_scoping(db, user, catalog):
    from backend.services.alerts import evaluate_alerts

    alert = PriceAlert(user_id=user.id, event_id=catalog["concert"].id, target_price=Decimal("100"))
    db.add(alert)
    db.flush()
    assert evaluate_alerts(db, []) == []
    assert evaluate_alerts(db, [alert.id + 1000]) == []
    assert evaluate_alerts(db, [alert.id]) == [alert.id]
    assert evaluate_alerts(db) == []


def test_movies_come_from_the_tmdb_snapshot_without_invented_runtimes(db):
    from backend.models import Movie
    from database.seeds.seed import snapshot_movies

    seed(db)
    snapshot = snapshot_movies()
    movies = db.scalars(select(Movie).where(Movie.tmdb_id.is_not(None)).order_by(Movie.id)).all()
    assert len(snapshot) == len(movies) == 20
    assert [m.tmdb_id for m in movies] == [m.tmdb_id for m in snapshot]
    assert all(m.runtime_minutes is None and m.metadata_fetched_at is None for m in movies)
    assert all(m.poster_path and m.genres for m in movies)
    hail_mary = next(m for m in movies if m.tmdb_id == 687163)
    assert hail_mary.title == "Project Hail Mary" and {g.name for g in hail_mary.genres} == {"Adventure", "Science Fiction"}


def test_booking_scenarios_have_consistent_inventory_and_history(db):
    import json
    from datetime import UTC
    from hashlib import sha256

    from backend.models import (
        BookingOrder,
        EventSection,
        Movie,
        OrderItem,
        Payment,
        Resale,
        ReserveSeat,
        Section,
        Theater,
        Ticket,
    )
    from database.seeds.scenarios import SPARSE_MOVIE_TITLE, scenario_event_id

    seed(db)
    now = datetime.now(UTC)
    events = {key: db.get(Event, scenario_event_id(db, f"booking-{key}"))
              for key in ("assigned", "ga", "movie", "unconfigured")}
    assert all(events.values())
    assert not events["unconfigured"].booking_enabled
    for key, mode, count in (("assigned", "assigned", 8), ("ga", "ga", 6), ("movie", "assigned", 8)):
        event = events[key]
        section = db.scalar(select(Section).join(EventSection).where(EventSection.event_id == event.id))
        tickets = db.scalars(select(Ticket).where(Ticket.event_id == event.id)).all()
        assert event.booking_enabled and event.starts_at > now
        assert event.max_tickets_per_user == 4 and event.resale_enabled
        assert section.section_type == mode and len(tickets) == section.capacity == count
        assert all((ticket.seat_id is not None) == (mode == "assigned") for ticket in tickets)
        assert {ticket.status for ticket in tickets} >= {"available", "sold"}
    show = db.scalar(select(Showtime).where(Showtime.event_id == events["movie"].id))
    assert show.starts_at == events["movie"].starts_at
    assert db.get(Theater, show.theater_id).venue_id == events["movie"].venue_id
    sparse_show = db.scalars(select(Showtime).join(Showtime.movie).where(
        Movie.title == SPARSE_MOVIE_TITLE)).all()
    assert all(show.event_id is None for show in sparse_show)
    holds = db.scalars(select(ReserveSeat)).all()
    assert {hold.status for hold in holds} >= {"active", "expired", "completed", "cancelled"}
    assert any(hold.status == "active" and hold.expires_at < now for hold in holds)
    assert all(hold.created_at < hold.expires_at for hold in holds)
    assert {row.status for row in db.scalars(select(Resale))} == {"active", "sold"}
    orders = db.scalars(select(BookingOrder)).all()
    assert {order.status for order in orders} == {"completed", "failed"}
    assert {payment.status for payment in db.scalars(select(Payment))} == {"succeeded", "failed"}
    failed = next(order for order in orders if order.status == "failed")
    failed_item = db.scalar(select(OrderItem).where(OrderItem.order_id == failed.id))
    assert db.get(Ticket, failed_item.ticket_id).status == "available"
    order_holds = {}
    for order in orders:
        matches = [hold for hold in holds if hold.user_id == order.user_id and
                   order.request_fingerprint == sha256(json.dumps(
                       {"hold_ids": [hold.id], "payment_method": "simulated"}, sort_keys=True,
                       separators=(",", ":")).encode()).hexdigest()]
        assert len(matches) == 1
        order_holds[order.idempotency_key] = matches[0]
        assert matches[0].created_at <= order.created_at < matches[0].expires_at
    original = next(order for order in orders if order.idempotency_key == "seed-original")
    resale_order = next(order for order in orders if order.idempotency_key == "seed-resale")
    sold_offer = db.scalar(select(Resale).where(Resale.status == "sold"))
    resale_hold = order_holds["seed-resale"]
    assert resale_hold.resale_id == sold_offer.id
    assert original.created_at < sold_offer.created_at <= resale_hold.created_at <= resale_order.created_at < resale_hold.expires_at


def test_normal_reseed_preserves_user_booking(db, patched_session):
    from backend.models import BookingOrder, OrderItem, Payment, Ticket
    from database.seeds.scenarios import scenario_event_id

    seed_module.run()
    event_id = scenario_event_id(db, "booking-ga")
    ticket = db.scalar(select(Ticket).where(Ticket.event_id == event_id, Ticket.status == "available"))
    user = db.scalar(select(User).where(User.email == "demo@example.com"))
    ticket.status, ticket.owner_id = "sold", user.id
    booking = BookingOrder(user_id=user.id, event_id=event_id, total_amount=ticket.price, currency="USD",
                           status="completed", idempotency_key="user-booking", request_fingerprint="a" * 64)
    db.add(booking)
    db.flush()
    db.add_all([OrderItem(order_id=booking.id, event_id=event_id, ticket_id=ticket.id, price=ticket.price),
                Payment(order_id=booking.id, amount=ticket.price, status="succeeded", payment_method="simulated")])
    db.commit()
    before = table_counts(db)
    seed_module.run()
    db.expire_all()
    assert table_counts(db) == before
    assert (db.get(Ticket, ticket.id).status, db.get(Ticket, ticket.id).owner_id) == ("sold", user.id)
    assert db.get(BookingOrder, booking.id).idempotency_key == "user-booking"
