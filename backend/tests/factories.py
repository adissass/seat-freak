from datetime import UTC, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import (
    Category,
    Event,
    EventSource,
    Genre,
    Movie,
    Showtime,
    Theater,
    TicketListing,
    User,
    Venue,
)

LOCAL_TZ = "America/New_York"
PASSWORD = "password123"
PASSWORD_HASH = "$2b$04$e2cilKpw/nAOwWx.CYFXpORLwp2zzZgUaanZBOGRNg61md7btqShK"


def tba_event_today(db: Session, name: str, venue_obj: Venue, now: datetime, days: int = 0) -> Event:
    """A time-TBA event stored like the sync stores one: local midnight of today (+ days) in its timezone."""
    tz = ZoneInfo(LOCAL_TZ)
    day = now.astimezone(tz).date().toordinal() + days
    obj = event(db, name, venue_obj, datetime.combine(datetime.fromordinal(day).date(), time.min, tzinfo=tz))
    obj.time_tba, obj.timezone = True, LOCAL_TZ
    db.flush()
    return obj


def user(db: Session, email: str, is_admin: bool = False) -> User:
    obj = User(email=email, password_hash=PASSWORD_HASH, display_name=email.split("@")[0], is_admin=is_admin)
    db.add(obj)
    db.flush()
    return obj


def category(db: Session, name: str, parent: str | None = None) -> Category:
    parent_obj = None
    if parent:
        parent_obj = db.scalar(select(Category).where(Category.name == parent, Category.parent_id.is_(None)))
        parent_obj = parent_obj or Category(name=parent)
    obj = Category(name=name, parent=parent_obj)
    db.add(obj)
    db.flush()
    return obj


def venue(db: Session, name: str, city: str, postal: str, lat: float | None, lon: float | None) -> Venue:
    obj = Venue(name=name, city=city, state="VA", postal_code=postal,
                latitude=Decimal(str(lat)) if lat is not None else None,
                longitude=Decimal(str(lon)) if lon is not None else None)
    db.add(obj)
    db.flush()
    return obj


def event(db: Session, name: str, venue_obj: Venue, starts_at: datetime, category_obj: Category | None = None) -> Event:
    obj = Event(name=name, venue_id=venue_obj.id, starts_at=starts_at, category_id=category_obj.id if category_obj else None)
    db.add(obj)
    db.flush()
    db.add(EventSource(event_id=obj.id, source_code="seed", external_id=f"test-{obj.id}", sale_status="onsale"))
    return obj


def listing(db: Session, target, source: str, price: str, fetched_at: datetime | None = None,
            max_price: str | None = None) -> TicketListing:
    key = "event_id" if isinstance(target, Event) else "showtime_id"
    obj = TicketListing(**{key: target.id}, source_code=source, min_price=Decimal(price),
                        max_price=Decimal(max_price) if max_price else None, currency="USD",
                        fetched_at=fetched_at or datetime.now(UTC))
    db.add(obj)
    db.flush()
    return obj


def movie(db: Session, title: str, tmdb_id: int | None = None, imdb_id: str | None = None,
          genres: list[str] = ()) -> Movie:
    genre_objs = []
    for name in genres:
        genre = db.scalar(select(Genre).where(Genre.name == name)) or Genre(name=name)
        genre_objs.append(genre)
    obj = Movie(title=title, tmdb_id=tmdb_id, imdb_id=imdb_id, genres=genre_objs, metadata_fetched_at=datetime.now(UTC))
    db.add(obj)
    db.flush()
    return obj


def theater(db: Session, key: str, name: str, city: str, postal: str, lat: float, lon: float) -> Theater:
    obj = Theater(source_code="seed", external_id=key, name=name, city=city, state="VA", postal_code=postal,
                  latitude=Decimal(str(lat)), longitude=Decimal(str(lon)))
    db.add(obj)
    db.flush()
    return obj


def showtime(db: Session, theater_obj: Theater, movie_obj: Movie, starts_at: datetime, price: str | None,
             fmt: str = "standard") -> Showtime:
    obj = Showtime(theater_id=theater_obj.id, movie_id=movie_obj.id, starts_at=starts_at, format=fmt, source_code="seed")
    db.add(obj)
    db.flush()
    if price is not None:
        listing(db, obj, "seed", price)
    return obj
