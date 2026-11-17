"""Named, deterministic demo scenarios for the frontend integration flows (issue #25).

Every scenario event has an event_sources row (source "seed", external_id "scenario:<key>") so it can be found
by a stable key; the fictional movie is found by its title. All prices are fictional estimates: "seed" and the
two "demo-seller-*" sources are internal, and nothing here comes from or claims to be a real provider.
Dates are relative to the seed date, so the scenarios stay upcoming.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.models import (
    Category,
    Event,
    EventSource,
    Movie,
    Order,
    PriceAlert,
    SavedItem,
    Showtime,
    Source,
    Theater,
    TicketListing,
    User,
    Venue,
)

TZ_NAME = "America/New_York"
TZ = ZoneInfo(TZ_NAME)
DEMO_SELLERS = [
    ("demo-seller-a", "Demo seller A (fictional estimates)"),
    ("demo-seller-b", "Demo seller B (fictional estimates)"),
]
SPARSE_MOVIE_TITLE = "Untitled Demo Feature (fictional)"


def scenario_key(key: str) -> str:
    return f"scenario:{key}"


def _event(session: Session, key: str, name: str, venue: Venue, category: Category, starts: datetime, *,
           time_tba: bool = False, status: str = "scheduled", sale_status: str = "onsale") -> Event:
    event = Event(name=name, venue=venue, category=category, starts_at=starts, timezone=TZ_NAME,
                  time_tba=time_tba, status=status)
    session.add(event)
    session.flush()
    session.add(EventSource(event_id=event.id, source_code="seed", external_id=scenario_key(key),
                            status=status, sale_status=sale_status))
    return event


def _price(session: Session, event: Event, source: str, price: str, fetched_at: datetime,
           sale_status: str | None = None) -> TicketListing:
    if sale_status is not None:
        session.add(EventSource(event_id=event.id, source_code=source, external_id=f"{scenario_key('seller')}:{event.id}",
                                sale_status=sale_status))
    listing = TicketListing(event_id=event.id, source_code=source, min_price=Decimal(price), currency="USD",
                            fetched_at=fetched_at)
    session.add(listing)
    return listing


def seed_scenarios(session: Session, today: date, now: datetime, *, users: list[User], categories: dict[str, Category],
                   venues: dict[str, Venue], theaters: dict[str, Theater]) -> dict[str, int]:
    session.execute(insert(Source).values([{"code": code, "name": name, "kind": "internal"} for code, name in DEMO_SELLERS])
                    .on_conflict_do_nothing(index_elements=["code"]))

    def at(days: int, clock: time) -> datetime:
        return datetime.combine(today + timedelta(days=days), clock, tzinfo=TZ)

    demo = users[0]
    multi = _event(session, "multi-seller", "Demo: Three Sellers, One Night", venues["moss-arts-center"],
                   categories["Rock"], at(3, time(19, 30)))
    _price(session, multi, "seed", "34.00", now)
    cheapest = _price(session, multi, "demo-seller-a", "32.50", now, sale_status="onsale")
    _price(session, multi, "demo-seller-b", "35.00", now, sale_status="onsale")

    unavailable = _event(session, "unavailable-seller", "Demo: Sold-Out Seller", venues["jefferson-center"],
                         categories["Bluegrass"], at(4, time(20, 0)))
    _price(session, unavailable, "demo-seller-a", "19.00", now, sale_status="soldout")
    _price(session, unavailable, "demo-seller-b", "24.00", now, sale_status="onsale")

    _event(session, "no-price", "Demo: Prices Not Announced", venues["berglund-center"], categories["Country"],
           at(10, time(19, 0)), sale_status="unknown")

    tba = _event(session, "time-tba", "Demo: Date Set, Time TBA", venues["lane-stadium"], categories["Football"],
                 at(6, time(0, 0)), time_tba=True)
    _price(session, tba, "seed", "42.00", now)

    late = _event(session, "late-night", "Demo: Midnight Showcase", venues["cassell-coliseum"], categories["Comedy"],
                  at(7, time(23, 30)))
    late_listing = _price(session, late, "seed", "18.00", now)

    cancelled = _event(session, "cancelled", "Demo: Cancelled Show", venues["moss-arts-center"], categories["Theatre"],
                       at(8, time(19, 30)), status="cancelled", sale_status="cancelled")
    _price(session, cancelled, "seed", "20.00", now - timedelta(days=2))

    drop = _event(session, "price-drop", "Demo: Price Drop Watch", venues["berglund-center"], categories["Basketball"],
                  at(14, time(19, 0)))
    for days_ago, price in ((9, "60.00"), (6, "52.00"), (3, "45.00"), (0, "38.00")):
        _price(session, drop, "seed", price, now - timedelta(days=days_ago))

    sparse = Movie(title=SPARSE_MOVIE_TITLE)
    session.add(sparse)
    session.flush()
    priced_show = Showtime(theater_id=theaters["lyric"].id, movie_id=sparse.id, starts_at=at(1, time(19, 0)),
                           format="standard", source_code="seed")
    unpriced_show = Showtime(theater_id=theaters["grandin"].id, movie_id=sparse.id, starts_at=at(1, time(21, 45)),
                             format="standard", source_code="seed")
    session.add_all([priced_show, unpriced_show])
    session.flush()
    session.add(TicketListing(showtime_id=priced_show.id, source_code="seed", min_price=Decimal("9.00"), currency="USD",
                              fetched_at=now))
    session.flush()

    session.add_all([
        SavedItem(user_id=demo.id, event_id=multi.id),
        SavedItem(user_id=demo.id, event_id=tba.id),
        SavedItem(user_id=demo.id, movie_id=sparse.id),
        PriceAlert(user_id=demo.id, event_id=drop.id, target_price=Decimal("40.00")),
        PriceAlert(user_id=demo.id, event_id=late.id, target_price=Decimal("10.00")),
        PriceAlert(user_id=demo.id, event_id=tba.id, target_price=Decimal("50.00"), is_active=False),
        Order(user_id=demo.id, listing_id=cheapest.id, quantity=2, unit_price=cheapest.min_price, currency="USD",
              status="confirmed"),
        Order(user_id=demo.id, listing_id=late_listing.id, quantity=1, unit_price=late_listing.min_price,
              currency="USD", status="cancelled"),
    ])
    session.flush()
    return {"scenario_events": 7, "scenario_movies": 1, "scenario_showtimes": 2}


def scenario_event_id(session: Session, key: str) -> int | None:
    """The event behind a scenario key, e.g. scenario_event_id(session, "multi-seller")."""
    return session.scalar(select(EventSource.event_id).where(EventSource.source_code == "seed",
                                                             EventSource.external_id == scenario_key(key)))
