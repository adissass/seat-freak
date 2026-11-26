from datetime import datetime
from decimal import Decimal

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from backend.clients.types import EventData, PerformerData, PriceData, VenueData
from backend.db import contains
from backend.models import (
    Category,
    Event,
    EventPerformer,
    EventSource,
    Performer,
    PerformerSource,
    Ticket,
    TicketListing,
    Venue,
    VenueSource,
)
from backend.models.events import LONGEST_LOCAL_DAY, STATUS_SEVERITY, valid_timezone
from backend.sync.matching import (
    RULES,
    EventCandidate,
    MatchRules,
    VenueCandidate,
    best_event_match,
    best_venue_match,
    performer_key,
    tokens,
)


def _linked(link_fk, entity_id, source: str):
    """A source never lists the same thing twice, so rows it already links to are not match candidates."""
    return exists().where(link_fk == entity_id, link_fk.class_.source_code == source)


CACHE_KEY = "sync_cache"


def _cache(session: Session) -> dict:
    """Per-run identity cache; the runner drops it whenever a record's savepoint rolls back."""
    return session.info.setdefault(CACHE_KEY, {})


def _find_link(session: Session, model, source: str, external_id: str):
    key = (model.__name__, source, external_id)
    cache = _cache(session)
    if key not in cache:
        cache[key] = session.scalar(select(model).where(model.source_code == source, model.external_id == external_id))
    return cache[key]


def _remember_link(session: Session, link) -> None:
    _cache(session)[(type(link).__name__, link.source_code, link.external_id)] = link


def _fill(obj: object, **values: object) -> None:
    for key, value in values.items():
        if value is not None and getattr(obj, key) is None:
            setattr(obj, key, value)


def resolve_venue(session: Session, source: str, data: VenueData, now: datetime, rules: MatchRules = RULES) -> Venue:
    link = _find_link(session, VenueSource, source, data.external_id)
    if link:
        venue = link.venue
    else:
        rows = session.scalars(
            select(Venue).where(func.lower(Venue.city) == data.city.lower(), ~_linked(VenueSource.venue_id, Venue.id, source))
        ).all()
        probe = VenueCandidate(0, data.name, data.city, data.state, data.latitude, data.longitude)
        candidates = [VenueCandidate(v.id, v.name, v.city, v.state, v.latitude, v.longitude) for v in rows]
        match_id = best_venue_match(probe, candidates, rules)
        venue = session.get(Venue, match_id) if match_id else None
        if venue is None:
            venue = Venue(name=data.name, city=data.city or "Unknown", country=data.country[:2])
            session.add(venue)
        link = VenueSource(venue=venue, source_code=source, external_id=data.external_id)
        session.add(link)
        _remember_link(session, link)
    _fill(venue, address=data.address, state=data.state, postal_code=data.postal_code,
          latitude=data.latitude, longitude=data.longitude, capacity=data.capacity)
    link.url = data.url
    link.fetched_at = now
    return venue


def resolve_category(session: Session, name: str | None, subcategory: str | None) -> Category | None:
    if not name:
        return None
    cache = _cache(session)
    key = ("Category", name, subcategory if subcategory != name else None)
    if key in cache:
        return cache[key]
    parent = session.scalar(select(Category).where(Category.name == name, Category.parent_id.is_(None)))
    if parent is None:
        parent = Category(name=name)
        session.add(parent)
        session.flush()
    category = parent
    if subcategory and subcategory != name:
        category = session.scalar(select(Category).where(Category.name == subcategory, Category.parent_id == parent.id))
        if category is None:
            category = Category(name=subcategory, parent_id=parent.id)
            session.add(category)
    cache[key] = category
    return category


def resolve_performer(session: Session, source: str, data: PerformerData, now: datetime) -> Performer:
    link = _find_link(session, PerformerSource, source, data.external_id)
    if link:
        performer = session.get(Performer, link.performer_id)
    else:
        key = performer_key(data.name)
        longest = max(tokens(data.name), key=len, default=data.name.lower())
        candidates = session.scalars(
            select(Performer)
            .where(Performer.name.ilike(contains(longest), escape="\\"), ~_linked(PerformerSource.performer_id, Performer.id, source))
            .order_by(Performer.id)
        ).all()
        performer = next((p for p in candidates if performer_key(p.name) == key), None)
        if performer is None:
            performer = Performer(name=data.name)
            session.add(performer)
            session.flush()
        link = PerformerSource(performer_id=performer.id, source_code=source, external_id=data.external_id)
        session.add(link)
        _remember_link(session, link)
    _fill(performer, performer_type=data.performer_type, image_url=data.image_url)
    link.url = data.url
    link.fetched_at = now
    return performer


def record_price(
    session: Session, source: str, price: PriceData | None, url: str | None, now: datetime,
    event_id: int | None = None, showtime_id: int | None = None, first_seen: bool = False,
) -> TicketListing | None:
    if price is None:
        return None
    cents = Decimal("0.01")
    low = price.min_price.quantize(cents)
    high = price.max_price.quantize(cents) if price.max_price is not None else None
    target = TicketListing.event_id == event_id if event_id else TicketListing.showtime_id == showtime_id
    latest = None if first_seen else session.scalar(
        select(TicketListing)
        .where(target, TicketListing.source_code == source)
        .order_by(TicketListing.fetched_at.desc(), TicketListing.id.desc())
        .limit(1)
    )
    if latest and (latest.min_price, latest.max_price, latest.currency) == (low, high, price.currency):
        return None
    listing = TicketListing(
        event_id=event_id, showtime_id=showtime_id, source_code=source, min_price=low,
        max_price=high, currency=price.currency, url=url, fetched_at=now,
    )
    session.add(listing)
    return listing


def upsert_event(session: Session, data: EventData, now: datetime, rules: MatchRules = RULES) -> Event:
    venue = resolve_venue(session, data.source, data.venue, now, rules)
    session.flush()
    category = resolve_category(session, data.category, data.subcategory)

    link = session.scalar(
        select(EventSource).where(EventSource.source_code == data.source, EventSource.external_id == data.external_id)
    )
    first_seen = link is None
    if link:
        event = session.scalar(select(Event).where(Event.id == link.event_id).with_for_update().execution_options(populate_existing=True))
    else:
        window = max(rules.event_start_window, LONGEST_LOCAL_DAY)
        rows = session.scalars(
            select(Event).where(
                Event.venue_id == venue.id,
                Event.starts_at.between(data.starts_at - window, data.starts_at + window),
                ~_linked(EventSource.event_id, Event.id, data.source),
            )
        ).all()
        timezone = valid_timezone(data.timezone)
        probe = EventCandidate(0, data.name, venue.id, data.starts_at, data.time_tba, timezone)
        candidates = [EventCandidate(e.id, e.name, e.venue_id, e.starts_at, e.time_tba, e.timezone) for e in rows]
        match_id = best_event_match(probe, candidates, rules)
        event = session.scalar(select(Event).where(Event.id == match_id).with_for_update().execution_options(populate_existing=True)) if match_id else None
        if event is None:
            event = Event(name=data.name, venue_id=venue.id, starts_at=data.starts_at, time_tba=data.time_tba, category=category,
                          timezone=timezone, image_url=data.image_url, status=data.status, performer_links=[])
            session.add(event)
            session.flush()
        link = EventSource(event_id=event.id, source_code=data.source, external_id=data.external_id)
        session.add(link)

    # Provider observations may refresh; issued local admission and its history must not move.
    protected = event.booking_enabled or session.scalar(select(Ticket.id).where(Ticket.event_id == event.id).limit(1)) is not None
    if not protected:
        if not first_seen and len(event.sources) == 1:
            event.starts_at, event.name, event.time_tba = data.starts_at, data.name, data.time_tba
        if event.time_tba and not data.time_tba:
            event.starts_at, event.time_tba = data.starts_at, False
        _fill(event, timezone=valid_timezone(data.timezone))
    _fill(event, image_url=data.image_url)
    if category is not None and event.category_id is None:
        event.category = category
    link.url = data.url
    link.status = data.status
    link.sale_status = data.sale_status
    link.fetched_at = now
    session.flush()
    statuses = session.scalars(select(EventSource.status).where(EventSource.event_id == event.id))
    if not protected:
        event.status = max(statuses, key=STATUS_SEVERITY.index)

    seen: set[int] = set()
    existing = {link.performer_id for link in event.performer_links}
    for order, performer_data in enumerate(data.performers, start=1):
        performer = resolve_performer(session, data.source, performer_data, now)
        if performer.id in seen or performer.id in existing:
            continue
        seen.add(performer.id)
        event.performer_links.append(
            EventPerformer(performer_id=performer.id, billing_order=len(existing) + len(seen), is_headliner=order == 1 and not existing)
        )

    record_price(session, data.source, data.price, data.url, now, event_id=event.id, first_seen=first_seen)
    session.flush()
    return event
