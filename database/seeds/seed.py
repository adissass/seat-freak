import argparse
import json
import random
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.clients.tmdb import parse_movie
from backend.clients.types import MovieData
from backend.db import Base, SessionLocal
from backend.models import (
    Category,
    Event,
    EventPerformer,
    EventSource,
    Genre,
    Order,
    Performer,
    PerformerSource,
    PriceAlert,
    SavedItem,
    Showtime,
    Theater,
    TicketListing,
    User,
    Venue,
    VenueSource,
)
from backend.services.alerts import evaluate_alerts
from backend.services.passwords import hash_password
from backend.sync.movies import upsert_movie
from database.seeds.booking import seed_booking
from database.seeds.scenarios import seed_scenarios

SOURCE = "seed"
TZ = ZoneInfo("America/New_York")
CENT = Decimal("0.01")

USERS = [
    ("demo@example.com", "password123", "Demo User", "Blacksburg", False),
    ("admin@example.com", "admin12345", "Admin", "Blacksburg", True),
    ("alex@example.com", "password123", "Alex Rivera", "Roanoke", False),
    ("jordan@example.com", "password123", "Jordan Lee", "Christiansburg", False),
    ("sam@example.com", "password123", "Sam Patel", "Blacksburg", False),
    ("casey@example.com", "password123", "Casey Morgan", "Salem", False),
]

CATEGORIES = {
    "Music": ["Bluegrass", "Rock", "Country", "Classical"],
    "Sports": ["Football", "Basketball"],
    "Arts & Theatre": ["Theatre", "Comedy"],
}

VENUES = [
    ("lane-stadium", "Lane Stadium", "185 Beamer Way", "Blacksburg", "24061", 37.2199, -80.4180, 65632),
    ("cassell-coliseum", "Cassell Coliseum", "675 Washington St SW", "Blacksburg", "24061", 37.2224, -80.4196, 8925),
    ("moss-arts-center", "Moss Arts Center", "190 Alumni Mall", "Blacksburg", "24061", 37.2316, -80.4176, 1260),
    ("berglund-center", "Berglund Center", "710 Williamson Rd NE", "Roanoke", "24016", 37.2830, -79.9330, 10000),
    ("jefferson-center", "Jefferson Center", "541 Luck Ave SW", "Roanoke", "24016", 37.2707, -79.9479, 900),
]

PERFORMERS = [
    ("new-river-ramblers", "The New River Ramblers", "band"),
    ("blue-ridge-collective", "Blue Ridge String Collective", "band"),
    ("star-city-comedy", "Star City Comedy Troupe", "comedian"),
    ("valley-symphony", "Valley Chamber Orchestra", "orchestra"),
    ("blacksburg-bisons", "Blacksburg Bisons", "team"),
    ("roanoke-rails", "Roanoke Rails", "team"),
    ("salem-sentinels", "Salem Sentinels", "team"),
    ("midnight-holler", "Midnight Holler", "band"),
    ("hollow-pines", "Hollow Pines", "band"),
]

EVENTS = [
    ("Bisons vs Rails", "Football", "lane-stadium", 3, time(15, 30), ["blacksburg-bisons", "roanoke-rails"], 35),
    ("Bisons vs Sentinels", "Basketball", "cassell-coliseum", 6, time(19, 0), ["blacksburg-bisons", "salem-sentinels"], 18),
    ("Rails vs Sentinels", "Basketball", "berglund-center", 9, time(19, 0), ["roanoke-rails", "salem-sentinels"], 15),
    ("The New River Ramblers: Fall Tour", "Bluegrass", "moss-arts-center", 2, time(19, 30), ["new-river-ramblers"], 28),
    ("Blue Ridge String Collective", "Bluegrass", "jefferson-center", 5, time(20, 0), ["blue-ridge-collective", "new-river-ramblers"], 24),
    ("Midnight Holler with Hollow Pines", "Rock", "berglund-center", 11, time(20, 0), ["midnight-holler", "hollow-pines"], 45),
    ("Hollow Pines Acoustic", "Country", "jefferson-center", 15, time(19, 30), ["hollow-pines"], 30),
    ("Star City Comedy Night", "Comedy", "jefferson-center", 4, time(21, 0), ["star-city-comedy"], 20),
    ("Valley Chamber Orchestra: Autumn Classics", "Classical", "moss-arts-center", 8, time(19, 30), ["valley-symphony"], 32),
    ("A Midsummer Night's Dream", "Theatre", "moss-arts-center", 12, time(19, 30), [], 22),
    ("Bisons vs Sentinels (Football)", "Football", "lane-stadium", 17, time(12, 0), ["blacksburg-bisons", "salem-sentinels"], 40),
    ("Midnight Holler: Album Release", "Rock", "cassell-coliseum", 21, time(20, 0), ["midnight-holler"], 38),
    ("Star City Comedy: Holiday Special", "Comedy", "berglund-center", 26, time(20, 0), ["star-city-comedy"], 25),
    ("Valley Chamber Orchestra: Winter Pops", "Classical", "jefferson-center", 29, time(19, 30), ["valley-symphony"], 36),
]

MOVIE_SNAPSHOT = Path(__file__).with_name("tmdb_movies.json")

TMDB_GENRES = [
    (28, "Action"), (12, "Adventure"), (16, "Animation"), (35, "Comedy"), (80, "Crime"), (99, "Documentary"),
    (18, "Drama"), (10751, "Family"), (14, "Fantasy"), (36, "History"), (27, "Horror"), (10402, "Music"),
    (9648, "Mystery"), (10749, "Romance"), (878, "Science Fiction"), (10770, "TV Movie"), (53, "Thriller"),
    (10752, "War"), (37, "Western"),
]


def snapshot_movies() -> list[MovieData]:
    """Real TMDB list results (no runtimes or IMDb ids; a TMDB sync fills those in)."""
    return [parse_movie(raw) for raw in json.loads(MOVIE_SNAPSHOT.read_text())["results"]]


THEATERS = [
    ("lyric", "The Lyric Theatre", "135 College Ave", "Blacksburg", "24060", 37.2296, -80.4139),
    ("grandin", "Grandin Theatre", "1310 Grandin Rd SW", "Roanoke", "24015", 37.2716, -79.9858),
    ("regal-nrv", "Regal New River Valley", "782 New River Rd", "Christiansburg", "24073", 37.1497, -80.4120),
]

THEATER_PRICES = {
    "lyric": {"standard": Decimal("9.00"), "matinee": Decimal("7.00")},
    "grandin": {"standard": Decimal("10.00"), "matinee": Decimal("8.00")},
    "regal-nrv": {"standard": Decimal("13.50"), "matinee": Decimal("10.50")},
}
FORMAT_SURCHARGE = {"standard": Decimal("0"), "3d": Decimal("3.00"), "imax": Decimal("6.00"), "dolby": Decimal("5.00")}
THEATER_FORMATS = {"lyric": ["standard"], "grandin": ["standard"], "regal-nrv": ["standard", "3d", "imax"]}
MATINEE_CUTOFF = time(16, 0)
SHOW_TIMES = [time(13, 15), time(16, 30), time(19, 0), time(21, 45)]


def seed_ticket_price(theater_key: str, fmt: str, starts_local: datetime) -> Decimal:
    tier = "matinee" if starts_local.time() < MATINEE_CUTOFF else "standard"
    return THEATER_PRICES[theater_key][tier] + FORMAT_SURCHARGE[fmt]


def reset(session: Session) -> None:
    tables = [t.name for t in Base.metadata.sorted_tables if t.name != "sources"]
    session.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


def _local(day: date, at: time) -> datetime:
    return datetime.combine(day, at, tzinfo=TZ)


def seed(session: Session, today: date | None = None) -> dict[str, int]:
    rng = random.Random(4604)
    today = today or datetime.now(TZ).date()
    now = datetime.now(UTC)

    users = [
        User(email=e, password_hash=hash_password(p), display_name=n, home_city=c, is_admin=a)
        for e, p, n, c, a in USERS
    ]
    session.add_all(users)

    categories: dict[str, Category] = {}
    for parent_name, children in CATEGORIES.items():
        parent = Category(name=parent_name)
        session.add(parent)
        for child in children:
            categories[child] = Category(name=child, parent=parent)
            session.add(categories[child])

    venues: dict[str, Venue] = {}
    for key, name, address, city, postal, lat, lon, capacity in VENUES:
        venue = Venue(
            name=name, address=address, city=city, state="VA", postal_code=postal, country="US",
            latitude=Decimal(str(lat)), longitude=Decimal(str(lon)), capacity=capacity,
        )
        venue.sources.append(VenueSource(source_code=SOURCE, external_id=key))
        venues[key] = venue
        session.add(venue)

    performers: dict[str, Performer] = {}
    for key, name, kind in PERFORMERS:
        performers[key] = Performer(name=name, performer_type=kind)
        session.add(performers[key])
    session.flush()
    for key, performer in performers.items():
        session.add(PerformerSource(performer_id=performer.id, source_code=SOURCE, external_id=key))

    events: list[Event] = []
    event_listings: dict[int, TicketListing] = {}
    for name, category, venue_key, days_out, at, performer_keys, base_price in EVENTS:
        event = Event(
            name=name, category=categories[category], venue=venues[venue_key],
            starts_at=_local(today + timedelta(days=days_out), at), timezone="America/New_York",
        )
        for order, key in enumerate(performer_keys, start=1):
            event.performer_links.append(
                EventPerformer(performer=performers[key], billing_order=order, is_headliner=order == 1)
            )
        session.add(event)
        session.flush()
        session.add(EventSource(
            event_id=event.id, source_code=SOURCE, external_id=f"event-{event.id}", sale_status="onsale",
        ))
        price = Decimal(base_price)
        for days_ago in (12, 9, 6, 3, 0):
            price = max(Decimal("5"), price * Decimal(str(rng.uniform(0.82, 1.08)))).quantize(CENT)
            listing = TicketListing(
                event_id=event.id, source_code=SOURCE, min_price=price,
                max_price=(price * Decimal(str(rng.uniform(2.5, 5)))).quantize(CENT), currency="USD",
                fetched_at=now - timedelta(days=days_ago, hours=rng.randint(0, 5)),
            )
            session.add(listing)
        event_listings[event.id] = listing
        events.append(event)

    session.add_all(Genre(tmdb_id=tmdb_id, name=name) for tmdb_id, name in TMDB_GENRES)
    session.flush()
    movies = [upsert_movie(session, data, now) for data in snapshot_movies()]

    theaters: dict[str, Theater] = {}
    for key, name, address, city, postal, lat, lon in THEATERS:
        theaters[key] = Theater(
            source_code=SOURCE, external_id=key, name=name, address=address, city=city, state="VA",
            postal_code=postal, latitude=Decimal(str(lat)), longitude=Decimal(str(lon)),
        )
    session.add_all(theaters.values())
    session.flush()

    showtime_listings: list[TicketListing] = []
    for day_offset in range(7):
        day = today + timedelta(days=day_offset)
        for key, theater in theaters.items():
            for movie in rng.sample(movies, 3):
                for at in sorted(rng.sample(SHOW_TIMES, rng.randint(2, 3))):
                    starts = _local(day, at)
                    fmt = rng.choice(THEATER_FORMATS[key])
                    showtime = Showtime(
                        theater_id=theater.id, movie_id=movie.id, starts_at=starts, format=fmt, source_code=SOURCE,
                    )
                    session.add(showtime)
                    session.flush()
                    listing = TicketListing(
                        showtime_id=showtime.id, source_code=SOURCE,
                        min_price=seed_ticket_price(key, fmt, starts), currency="USD", fetched_at=now,
                    )
                    session.add(listing)
                    showtime_listings.append(listing)
    session.flush()

    for user in users:
        for event in rng.sample(events, rng.randint(2, 5)):
            session.add(SavedItem(user_id=user.id, event_id=event.id))
        for movie in rng.sample(movies, rng.randint(1, 2)):
            session.add(SavedItem(user_id=user.id, movie_id=movie.id))

    demo = users[0]
    first_event = events[3]
    session.add_all([
        PriceAlert(user_id=demo.id, event_id=first_event.id,
                   target_price=event_listings[first_event.id].min_price + Decimal("5")),
        PriceAlert(user_id=demo.id, event_id=events[5].id, target_price=Decimal("10.00")),
        PriceAlert(user_id=demo.id, movie_id=movies[2].id, target_price=Decimal("8.00")),
        PriceAlert(user_id=users[2].id, event_id=events[0].id, target_price=Decimal("20.00")),
    ])

    orders = 0
    for user in users:
        for event in rng.sample(events, rng.randint(1, 3)):
            listing = event_listings[event.id]
            session.add(Order(
                user_id=user.id, listing_id=listing.id, quantity=rng.randint(1, 4),
                unit_price=listing.min_price, currency=listing.currency,
                status=rng.choices(["confirmed", "cancelled"], weights=[9, 1])[0],
            ))
            orders += 1
        listing = rng.choice(showtime_listings)
        session.add(Order(
            user_id=user.id, listing_id=listing.id, quantity=rng.randint(1, 3),
            unit_price=listing.min_price, currency=listing.currency,
        ))
        orders += 1
    session.flush()

    scenarios = seed_scenarios(session, today, now, users=users, categories=categories, venues=venues, theaters=theaters)
    booking = seed_booking(session, today, now, users=users, categories=categories, venues=venues, theaters=theaters)
    triggered = evaluate_alerts(session)
    return {
        "users": len(users), "venues": len(venues), "events": len(events), "movies": len(movies),
        "theaters": len(theaters), "showtimes": len(showtime_listings), "orders": orders,
        **scenarios, **booking, "alerts_triggered": len(triggered),
    }


def run(reset_first: bool = False) -> None:
    with SessionLocal() as session:
        if reset_first:
            reset(session)
        elif session.scalar(select(User.id).limit(1)) is not None:
            print("Database already has data; rerun with --reset to wipe and reseed.")
            return
        counts = seed(session)
        session.commit()
    print("Seeded: " + ", ".join(f"{k}={v}" for k, v in counts.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load demo data")
    parser.add_argument("--reset", action="store_true", help="truncate all tables before seeding")
    run(parser.parse_args().reset)
