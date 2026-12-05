from datetime import datetime
from typing import Literal

from sqlalchemy import ColumnElement, Select, case, func, literal, or_, select, true, union_all
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from backend.config import get_settings
from backend.db import contains
from backend.models import Category, Event, Movie, Showtime, Theater, Ticket, Venue, available_listings, current_listings
from backend.models.events import LONGEST_LOCAL_DAY
from backend.schemas.catalog import EventSummary, PriceOut, ShowtimeOut, TheaterOut

EARTH_RADIUS_MILES = 3958.8
ParentCategory = aliased(Category)


def price_out(row) -> PriceOut:
    return PriceOut(
        listing_id=row.id, source=row.source_code, min_price=row.min_price, max_price=row.max_price,
        currency=row.currency, url=row.url, fetched_at=row.fetched_at,
    )


def cheapest_for(event_id):
    """Cheapest available listing for one event; LATERAL so Postgres probes the listing index per event."""
    cl = available_listings.c
    return (
        select(cl.min_price, cl.currency, cl.source_code)
        .where(cl.event_id == event_id)
        .order_by(cl.min_price, cl.fetched_at.desc(), cl.id)
        .limit(1)
        .lateral("cheapest")
    )


def event_summary_query() -> tuple[Select, object]:
    cheapest = cheapest_for(Event.id)
    local_price = (select(func.min(Ticket.price)).where(
        Ticket.event_id == Event.id, Ticket.status == "available", Event.booking_enabled.is_(True),
    ).correlate(Event).scalar_subquery())
    query = (
        select(
            local_price.label("booking_price"),
            Event, Venue.name.label("venue_name"), Venue.city, Venue.state,
            Category.name.label("category"), ParentCategory.name.label("parent_category"),
            cheapest.c.min_price, cheapest.c.currency, cheapest.c.source_code,
        )
        .join(Venue, Venue.id == Event.venue_id)
        .outerjoin(Category, Category.id == Event.category_id)
        .outerjoin(ParentCategory, ParentCategory.id == Category.parent_id)
        .outerjoin(cheapest, true())
    )
    return query, cheapest


def event_summary(row) -> EventSummary:
    event = row.Event
    return EventSummary(
        id=event.id, name=event.name, starts_at=event.starts_at, time_tba=event.time_tba, status=event.status,
        timezone=event.timezone,
        category=row.category, parent_category=row.parent_category, venue_name=row.venue_name,
        city=row.city, state=row.state, image_url=event.image_url,
        cheapest_price=row.min_price, currency=row.currency, cheapest_source=row.source_code,
        booking_enabled=event.booking_enabled, booking_price=row.booking_price,
    )


def search_events(
    session: Session,
    *,
    q: str | None,
    city: str | None,
    state: str | None,
    start: datetime,
    end: datetime | None,
    category: str | None,
    max_price: float | None,
    sort: Literal["date", "price"],
    order: Literal["asc", "desc"],
    limit: int,
    offset: int,
) -> tuple[int, list[EventSummary]]:
    query, cheapest = event_summary_query()
    display_price = case((Event.booking_enabled, query.selected_columns.booking_price), else_=cheapest.c.min_price)
    tba_floor = start - LONGEST_LOCAL_DAY if start.replace(tzinfo=None) >= datetime.min + LONGEST_LOCAL_DAY else start
    filters: list[ColumnElement[bool]] = [
        Event.starts_at >= tba_floor, or_(Event.starts_at >= start, Event.available_until > start),
    ]
    if end:
        filters.append(Event.starts_at <= end)
    if q:
        filters.append(Event.name.ilike(contains(q), escape="\\"))
    if city:
        filters.append(func.lower(Venue.city) == city.lower())
    if state:
        filters.append(func.upper(Venue.state) == state.upper())
    if category:
        filters.append(or_(func.lower(Category.name) == category.lower(), func.lower(ParentCategory.name) == category.lower()))

    counted = (
        select(func.count(Event.id))
        .join(Venue, Venue.id == Event.venue_id)
        .outerjoin(Category, Category.id == Event.category_id)
        .outerjoin(ParentCategory, ParentCategory.id == Category.parent_id)
        .where(*filters)
    )
    if max_price is not None:
        price_filter = display_price <= max_price
        query = query.where(price_filter)
        counted = counted.outerjoin(cheapest, true()).where(price_filter)
    query = query.where(*filters)

    total = session.scalar(counted)
    key = display_price if sort == "price" else Event.starts_at
    key = key.asc().nulls_last() if order == "asc" else key.desc().nulls_last()
    rows = session.execute(query.order_by(key, Event.starts_at, Event.id).limit(limit).offset(offset)).all()
    return total, [event_summary(r) for r in rows]


def event_summaries(session: Session, event_ids: list[int]) -> dict[int, EventSummary]:
    if not event_ids:
        return {}
    query, _ = event_summary_query()
    return {r.Event.id: event_summary(r) for r in session.execute(query.where(Event.id.in_(event_ids)))}


def current_prices_for_event(session: Session, event_id: int, *, available_only: bool = True) -> list[PriceOut]:
    """Latest price per source, cheapest first; only sellers still selling unless available_only is False."""
    view = available_listings if available_only else current_listings
    rows = session.execute(
        select(view).where(view.c.event_id == event_id).order_by(view.c.min_price, view.c.source_code)
    ).all()
    return [price_out(r) for r in rows]


def distance_miles(lat: float, lon: float):
    lat1, lon1 = func.radians(literal(lat)), func.radians(literal(lon))
    lat2, lon2 = func.radians(Theater.latitude), func.radians(Theater.longitude)
    h = func.power(func.sin((lat2 - lat1) / 2), 2) + func.cos(lat1) * func.cos(lat2) * func.power(func.sin((lon2 - lon1) / 2), 2)
    return 2 * EARTH_RADIUS_MILES * func.asin(func.sqrt(h))


def resolve_zip(session: Session, postal_code: str) -> tuple[float, float] | None:
    zip5 = postal_code.strip()[:5]
    for predicate in (lambda col: func.left(col, 5) == zip5, lambda col: func.left(col, 3) == zip5[:3]):
        points = union_all(
            select(Theater.latitude.label("lat"), Theater.longitude.label("lon")).where(predicate(Theater.postal_code)),
            select(Venue.latitude, Venue.longitude).where(predicate(Venue.postal_code)),
        ).subquery()
        lat, lon = session.execute(select(func.avg(points.c.lat), func.avg(points.c.lon))).one()
        if lat is not None:
            return float(lat), float(lon)
    return None


def cheapest_per_showtime():
    cl = available_listings.c
    return (
        select(available_listings)
        .where(cl.showtime_id.is_not(None))
        .ext(distinct_on(cl.showtime_id))
        .order_by(cl.showtime_id, cl.min_price, cl.fetched_at.desc(), cl.id)
        .subquery("showtime_price")
    )


def find_showtimes(
    session: Session,
    *,
    movie_id: int,
    origin: tuple[float, float] | None,
    radius_miles: float,
    start: datetime,
    end: datetime,
    sort: Literal["time", "price"],
    limit: int,
    priced_only: bool = False,
) -> list[ShowtimeOut]:
    price = cheapest_per_showtime()
    distance = distance_miles(*origin) if origin is not None else None
    query = (
        select(Showtime, Theater, Movie.title, (distance if distance is not None else literal(None)).label("distance"), price)
        .join(Theater, Theater.id == Showtime.theater_id)
        .join(Movie, Movie.id == Showtime.movie_id)
        .outerjoin(price, price.c.showtime_id == Showtime.id)
        .where(Showtime.movie_id == movie_id, Showtime.starts_at.between(start, end))
    )
    if priced_only:
        query = query.where(price.c.id.is_not(None))
    if distance is not None:
        query = query.where(Theater.latitude.is_not(None), distance <= radius_miles)
    by_price = price.c.min_price.asc().nulls_last()
    keys = [by_price, distance, Showtime.starts_at] if sort == "price" else [Showtime.starts_at, distance, by_price]
    rows = session.execute(query.order_by(*(k for k in keys if k is not None), Showtime.id).limit(limit)).all()
    return [
        ShowtimeOut(
            showtime_id=r.Showtime.id, booking_event_id=r.Showtime.event_id,
            movie_id=r.Showtime.movie_id, movie_title=r.title,
            starts_at=r.Showtime.starts_at, format=r.Showtime.format, timezone=get_settings().local_timezone,
            theater=TheaterOut.model_validate(r.Theater),
            distance_miles=round(r.distance, 2) if r.distance is not None else None,
            price=price_out(r) if r.id is not None else None, booking_url=r.Showtime.booking_url,
        )
        for r in rows
    ]
