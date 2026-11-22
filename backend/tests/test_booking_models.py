from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from backend.models import (
    BookingOrder,
    Event,
    EventSection,
    OrderItem,
    Payment,
    Resale,
    ReserveSeat,
    Seat,
    Section,
    Ticket,
    Venue,
)
from backend.tests import factories
from backend.tests.test_models import assert_rejected


@pytest.fixture
def booking(db, catalog, user):
    venue, event = catalog["moss"], catalog["concert"]
    venue.address, venue.capacity = "1 Main St", 6
    event.event_type, event.max_tickets_per_user, event.resale_enabled = "concert", 4, True
    db.flush()
    assigned = Section(venue_id=venue.id, name="Stalls", section_type="assigned", capacity=2)
    ga = Section(venue_id=venue.id, name="Floor", section_type="ga", capacity=2)
    db.add_all([assigned, ga])
    db.flush()
    for section in (assigned, ga):
        db.add(EventSection(event_id=event.id, section_id=section.id, venue_id=venue.id, price=Decimal("12.50")))
    db.flush()
    seats = [Seat(section_id=assigned.id, row_number="A", seat_number=str(n)) for n in (1, 2)]
    db.add_all(seats)
    db.flush()
    ticket = Ticket(event_id=event.id, section_id=assigned.id, seat_id=seats[0].id, price=Decimal("12.50"))
    db.add(ticket)
    db.flush()
    return {"venue": venue, "event": event, "assigned": assigned, "ga": ga, "seats": seats, "ticket": ticket}


def rejected_sql(db, statement):
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(statement)


@pytest.mark.parametrize("fields", [{"capacity": 0}, {"section_type": "standing"}, {"name": "Stalls"}, {"capacity": 5}])
def test_section_constraints(db, booking, fields):
    assert_rejected(db, Section(**({"venue_id": booking["venue"].id, "name": "New", "section_type": "ga", "capacity": 1} | fields)))


def test_unconfigured_venue_cannot_have_local_layout(db, catalog):
    assert_rejected(db, Section(venue_id=catalog["moss"].id, name="Floor", section_type="ga", capacity=1))


def test_seats_need_assigned_section_and_layout_capacity(db, booking):
    assert_rejected(db, Seat(section_id=booking["ga"].id, row_number="A", seat_number="1"))
    assert_rejected(db, Seat(section_id=booking["assigned"].id, row_number="A", seat_number="3"))
    rejected_sql(db, update(Section).where(Section.id == booking["assigned"].id).values(section_type="ga"))
    rejected_sql(db, update(Section).where(Section.id == booking["assigned"].id).values(capacity=1))
    rejected_sql(db, update(Venue).where(Venue.id == booking["venue"].id).values(capacity=3))
    rejected_sql(db, update(Venue).where(Venue.id == booking["venue"].id).values(capacity=None))


def test_allocations_match_event_and_section_venue(db, booking, catalog):
    for venue_id in (booking["venue"].id, catalog["berglund"].id):
        assert_rejected(db, EventSection(event_id=catalog["game"].id, section_id=booking["assigned"].id,
                                        venue_id=venue_id, price=10))
    rejected_sql(db, update(Event).where(Event.id == booking["event"].id).values(venue_id=catalog["berglund"].id))


@pytest.mark.parametrize("fields", [
    {"seat_id": None}, {"price": -1}, {"price": Decimal("NaN")},
    {"status": "held"}, {"owner_id": 999999}, {"status": "sold"},
])
def test_ticket_constraints(db, booking, fields):
    assert_rejected(db, Ticket(**({"event_id": booking["event"].id, "section_id": booking["assigned"].id,
                                  "seat_id": booking["seats"][1].id, "price": 10} | fields)))


def test_ticket_seat_is_unique_per_event_and_matches_section(db, booking, now):
    t = booking["ticket"]
    assert_rejected(db, Ticket(event_id=t.event_id, section_id=t.section_id, seat_id=t.seat_id, price=10))
    assert_rejected(db, Ticket(event_id=t.event_id, section_id=booking["ga"].id, seat_id=t.seat_id, price=10))
    other = Section(venue_id=booking["venue"].id, name="Balcony", section_type="assigned", capacity=1)
    db.add(other)
    db.flush()
    db.add(EventSection(event_id=t.event_id, section_id=other.id, venue_id=booking["venue"].id, price=10))
    db.flush()
    assert_rejected(db, Ticket(event_id=t.event_id, section_id=other.id, seat_id=t.seat_id, price=10))
    event = factories.event(db, "Next performance", booking["venue"], now + timedelta(days=4))
    db.add(EventSection(event_id=event.id, section_id=t.section_id, venue_id=booking["venue"].id, price=10))
    db.flush()
    db.add(Ticket(event_id=event.id, section_id=t.section_id, seat_id=t.seat_id, price=10))
    db.flush()
    rejected_sql(db, update(Ticket).where(Ticket.id == t.id).values(seat_id=booking["seats"][1].id))


def test_ga_stock_counts_cancelled_units_and_cannot_exceed_capacity(db, booking):
    values = {"event_id": booking["event"].id, "section_id": booking["ga"].id, "price": 10}
    db.add_all([Ticket(**values), Ticket(**values, status="cancelled")])
    db.flush()
    assert_rejected(db, Ticket(**values))
    rejected_sql(db, update(Section).where(Section.id == booking["ga"].id).values(capacity=1))
    rejected_sql(db, update(Section).where(Section.id == booking["ga"].id).values(section_type="assigned"))


def order(db, booking, user, key):
    result = BookingOrder(user_id=user.id, event_id=booking["event"].id, total_amount=Decimal("12.50"),
                          idempotency_key=key, request_fingerprint="a" * 64)
    db.add(result)
    db.flush()
    return result


def test_booking_order_idempotency_and_historical_ticket_lines(db, booking, user, catalog):
    first = order(db, booking, user, "first")
    assert_rejected(db, BookingOrder(user_id=user.id, event_id=first.event_id, total_amount=10,
                                     idempotency_key="first", request_fingerprint="b" * 64))
    second = order(db, booking, user, "resale")
    for o in (first, second):
        db.add(OrderItem(order_id=o.id, event_id=o.event_id, ticket_id=booking["ticket"].id, price=12.50))
        db.flush()
    assert_rejected(db, OrderItem(order_id=first.id, event_id=first.event_id, ticket_id=booking["ticket"].id, price=12.50))
    assert_rejected(db, OrderItem(order_id=first.id, event_id=catalog["game"].id, ticket_id=booking["ticket"].id, price=12.50))
    other_user = factories.user(db, "other-booker@example.com")
    order(db, booking, other_user, "first")
    db.add(Payment(order_id=first.id, amount=12.50, status="succeeded"))
    db.flush()
    assert_rejected(db, Payment(order_id=first.id, amount=12.50))
    rejected_sql(db, Ticket.__table__.delete().where(Ticket.id == booking["ticket"].id))
    rejected_sql(db, BookingOrder.__table__.delete().where(BookingOrder.id == first.id))


@pytest.mark.parametrize("fields", [
    {"total_amount": -1}, {"total_amount": Decimal("NaN")}, {"currency": "EUR"}, {"status": "confirmed"},
    {"idempotency_key": ""}, {"idempotency_key": "has space"}, {"request_fingerprint": "not-a-digest"},
])
def test_booking_order_checks(db, booking, user, fields):
    assert_rejected(db, BookingOrder(**({"user_id": user.id, "event_id": booking["event"].id,
        "total_amount": 10, "idempotency_key": "key", "request_fingerprint": "a" * 64} | fields)))


@pytest.mark.parametrize("fields", [{"amount": -1}, {"amount": Decimal("NaN")}, {"status": "refunded"}, {"payment_method": "real_card"}])
def test_payment_checks(db, booking, user, fields):
    o = order(db, booking, user, "payment")
    assert_rejected(db, Payment(**({"order_id": o.id, "amount": 10} | fields)))


def test_active_holds_are_exclusive_even_after_clock_expiry(db, booking, user, now):
    values = {"user_id": user.id, "ticket_id": booking["ticket"].id, "quoted_price": 12.50,
              "created_at": now - timedelta(minutes=10), "expires_at": now - timedelta(minutes=5)}
    hold = ReserveSeat(**values)
    db.add(hold)
    db.flush()
    assert_rejected(db, ReserveSeat(**values))
    hold.status = "expired"
    db.flush()
    db.add(ReserveSeat(**(values | {"created_at": now, "expires_at": now + timedelta(minutes=5)})))
    db.flush()
    assert len(db.scalars(select(ReserveSeat)).all()) == 2


@pytest.mark.parametrize("fields", [{"quoted_price": -1}, {"quoted_price": Decimal("NaN")}, {"status": "held"}, {"expires_at": None}])
def test_hold_checks(db, booking, user, now, fields):
    assert_rejected(db, ReserveSeat(**({"user_id": user.id, "ticket_id": booking["ticket"].id,
        "quoted_price": 10, "expires_at": now + timedelta(minutes=5)} | fields)))


def test_resale_identity_and_active_offer_uniqueness(db, booking, user, now):
    ticket = booking["ticket"]
    ticket.owner_id, ticket.status = user.id, "sold"
    db.flush()
    resale = Resale(seller_id=user.id, ticket_id=ticket.id, price=15)
    db.add(resale)
    db.flush()
    assert_rejected(db, Resale(seller_id=user.id, ticket_id=ticket.id, price=16))
    assert_rejected(db, Resale(seller_id=user.id, ticket_id=ticket.id, price=0, status="cancelled"))
    ga = Ticket(event_id=ticket.event_id, section_id=booking["ga"].id, price=10)
    db.add(ga)
    db.flush()
    assert_rejected(db, ReserveSeat(user_id=user.id, ticket_id=ga.id, resale_id=resale.id,
                                    quoted_price=15, expires_at=now + timedelta(minutes=5)))
    purchase = order(db, booking, user, "resale-history")
    assert_rejected(db, OrderItem(order_id=purchase.id, event_id=ticket.event_id, ticket_id=ga.id,
                                  resale_id=resale.id, price=15))
    db.add(OrderItem(order_id=purchase.id, event_id=ticket.event_id, ticket_id=ticket.id, resale_id=resale.id, price=15))
    db.flush()
    resale.status = "sold"
    db.flush()
    db.add(Resale(seller_id=user.id, ticket_id=ticket.id, price=16))
    db.flush()


def test_publication_requires_venue_and_inventory(db, catalog, booking):
    event = booking["event"]
    event.booking_enabled = True
    db.flush()
    assert event.booking_enabled
    missing = catalog["game"]
    rejected_sql(db, update(Event).where(Event.id == missing.id).values(
        event_type="sports", max_tickets_per_user=4, resale_enabled=False, booking_enabled=True))
    rejected_sql(db, update(Event).where(Event.id == event.id).values(time_tba=True))
    rejected_sql(db, update(Event).where(Event.id == event.id).values(max_tickets_per_user=None))


def test_publication_rejects_incomplete_venue_and_past_or_empty_occurrence(db, booking, now):
    event, venue = booking["event"], booking["venue"]
    venue.address = None
    db.flush()
    rejected_sql(db, update(Event).where(Event.id == event.id).values(booking_enabled=True))
    venue.address = "1 Main St"
    db.flush()
    rejected_sql(db, update(Event).where(Event.id == event.id).values(booking_enabled=True, starts_at=now - timedelta(days=1)))
    empty = factories.event(db, "No stock", venue, now + timedelta(days=2))
    db.flush()
    rejected_sql(db, update(Event).where(Event.id == empty.id).values(
        event_type="concert", max_tickets_per_user=4, resale_enabled=False, booking_enabled=True))


def test_movie_publication_requires_matching_configured_screening(db, catalog, booking):
    event, venue = booking["event"], booking["venue"]
    event.event_type = "movie"
    db.flush()
    rejected_sql(db, update(Event).where(Event.id == event.id).values(booking_enabled=True))
    show = catalog["near_late"]
    show.event_id = event.id
    db.flush()
    rejected_sql(db, update(Event).where(Event.id == event.id).values(booking_enabled=True))
    show.starts_at, show.theater.venue_id = event.starts_at, venue.id
    db.flush()
    event.booking_enabled = True
    db.flush()
    duplicate = catalog["pricey"]
    rejected_sql(db, update(type(duplicate)).where(type(duplicate).id == duplicate.id).values(event_id=event.id))
