from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import DataError, IntegrityError

from backend.db import Base, contains, get_db
from backend.models import (
    Category,
    Event,
    EventSource,
    Order,
    Performer,
    PriceAlert,
    SavedItem,
    TicketListing,
    User,
    VenueSource,
    current_listings,
)
from backend.tests import factories


def assert_rejected(db, obj):
    with pytest.raises((IntegrityError, DataError)), db.begin_nested():
        db.add(obj)
        db.flush()


def test_migration_creates_every_model_table_and_view(db):
    inspector = inspect(db.connection())
    assert set(Base.metadata.tables) <= set(inspector.get_table_names())
    assert {"current_listings", "available_listings"} <= set(inspector.get_view_names())
    assert db.execute(select(1).select_from(current_listings)).first() is None


@pytest.mark.parametrize(
    "fields",
    [
        {"min_price": Decimal("-1")},
        {"min_price": Decimal("50"), "max_price": Decimal("10")},
        {"currency": "usd"},
        {"event_id": None},
    ],
)
def test_ticket_listing_checks(db, catalog, fields):
    values = {"event_id": catalog["concert"].id, "source_code": "seed", "min_price": Decimal("10"), "currency": "USD"} | fields
    assert_rejected(db, TicketListing(**values))


def test_ticket_listing_cannot_target_event_and_showtime(db, catalog):
    assert_rejected(db, TicketListing(event_id=catalog["concert"].id, showtime_id=catalog["near_late"].id,
                                      source_code="seed", min_price=Decimal("10")))


def test_ticket_listing_requires_known_source(db, catalog):
    assert_rejected(db, TicketListing(event_id=catalog["concert"].id, source_code="stubhub", min_price=Decimal("10")))


def test_source_external_id_is_unique(db, catalog):
    venue = catalog["concert"].venue
    db.add(VenueSource(venue_id=venue.id, source_code="ticketmaster", external_id="KovZpZA"))
    db.flush()
    assert_rejected(db, VenueSource(venue_id=venue.id, source_code="ticketmaster", external_id="KovZpZA"))


def test_email_is_unique_case_insensitively(db):
    factories.user(db, "Taken@Example.com")
    assert_rejected(db, User(email="taken@example.com", password_hash="x", display_name="dup"))


def test_top_level_category_names_are_unique(db):
    db.add(Category(name="Music"))
    db.flush()
    assert_rejected(db, Category(name="Music"))


def test_saved_items_need_exactly_one_target_and_no_duplicates(db, user, catalog):
    assert_rejected(db, SavedItem(user_id=user.id))
    assert_rejected(db, SavedItem(user_id=user.id, event_id=catalog["concert"].id, movie_id=catalog["movie"].id))
    db.add(SavedItem(user_id=user.id, event_id=catalog["concert"].id))
    db.flush()
    assert_rejected(db, SavedItem(user_id=user.id, event_id=catalog["concert"].id))


def test_price_alert_checks(db, user, catalog):
    assert_rejected(db, PriceAlert(user_id=user.id, event_id=catalog["concert"].id, target_price=Decimal("0")))
    assert_rejected(db, PriceAlert(user_id=user.id, event_id=catalog["concert"].id, target_price=Decimal("5"),
                                   triggered_listing_id=catalog["past_listing"].id))


def test_status_checks(db, user, catalog):
    assert_rejected(db, Order(user_id=user.id, listing_id=catalog["past_listing"].id, quantity=1, unit_price=Decimal("5"),
                              currency="USD", status="refunded"))
    assert_rejected(db, EventSource(event_id=catalog["concert"].id, source_code="seed", external_id="x", sale_status="gone"))
    assert_rejected(db, EventSource(event_id=catalog["concert"].id, source_code="seed", external_id="y", status="unknown"))


def test_order_quantity_and_listing_restrict(db, user, catalog):
    listing = catalog["past_listing"]
    assert_rejected(db, Order(user_id=user.id, listing_id=listing.id, quantity=11, unit_price=Decimal("5"), currency="USD"))
    db.add(Order(user_id=user.id, listing_id=listing.id, quantity=2, unit_price=Decimal("5"), currency="USD"))
    db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():
        db.delete(listing)
        db.flush()


def test_current_listings_view_keeps_latest_snapshot_per_source(db, catalog, now):
    concert = catalog["concert"]
    rows = db.execute(
        select(current_listings.c.source_code, current_listings.c.min_price)
        .where(current_listings.c.event_id == concert.id)
        .order_by(current_listings.c.source_code)
    ).all()
    assert rows == [("seed", Decimal("32.50")), ("ticketmaster", Decimal("35.00"))]

    factories.listing(db, concert, "ticketmaster", "29.99", now + timedelta(minutes=1))
    latest = db.scalar(select(current_listings.c.min_price).where(
        current_listings.c.event_id == concert.id, current_listings.c.source_code == "ticketmaster"))
    assert latest == Decimal("29.99")
    history = db.scalars(select(TicketListing).where(TicketListing.event_id == concert.id)).all()
    assert len(history) == 4


def test_deleting_user_cascades_to_their_activity(db, user, catalog):
    db.add_all([
        SavedItem(user_id=user.id, movie_id=catalog["movie"].id),
        PriceAlert(user_id=user.id, movie_id=catalog["movie"].id, target_price=Decimal("5")),
    ])
    db.flush()
    db.delete(user)
    db.flush()
    assert db.scalar(select(SavedItem.id)) is None
    assert db.scalar(select(PriceAlert.id)) is None


def test_one_alert_per_user_and_item(db, user, catalog):
    db.add(PriceAlert(user_id=user.id, event_id=catalog["concert"].id, target_price=Decimal("5")))
    db.flush()
    assert_rejected(db, PriceAlert(user_id=user.id, event_id=catalog["concert"].id, target_price=Decimal("9")))


def test_external_strings_are_trimmed_to_column_length(db, catalog):
    event = Event(name="x" * 1000, venue_id=catalog["moss"].id, starts_at=catalog["concert"].starts_at, timezone="Z" * 99)
    performer = Performer(name="名" * 500)
    db.add_all([event, performer])
    db.flush()
    assert len(event.name) == 300 and len(event.timezone) == 64 and len(performer.name) == 200
    event.name = "y" * 400
    db.flush()
    assert event.name == "y" * 300


def test_user_strings_are_not_silently_trimmed(db):
    assert_rejected(db, User(email="a@example.com", password_hash="x", display_name="d" * 101))


def test_unicode_round_trips(db):
    name = "Beyoncé 東京事変 🎸 Ñandú"
    category = factories.category(db, name)
    db.expire_all()
    assert db.get(Category, category.id).name == name


def test_top_level_category_factory_without_parent(db):
    assert factories.category(db, "Film").parent_id is None


@pytest.mark.parametrize(
    ("text", "pattern"),
    [("50%", "%50\\%%"), ("a_b", "%a\\_b%"), ("back\\slash", "%back\\\\slash%"), ("", "%%")],
)
def test_contains_escapes_like_wildcards(text, pattern):
    assert contains(text) == pattern


def test_get_db_yields_and_closes_a_session():
    sessions = get_db()
    session = next(sessions)
    assert session.is_active
    sessions.close()
