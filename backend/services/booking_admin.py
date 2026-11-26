"""Admin configuration: drafts are editable, issued inventory/history is immutable."""
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.models import BookingOrder, Event, EventSection, Movie, OrderItem, Seat, Section, Showtime, Theater, Ticket, Venue
from backend.schemas import booking as b
from backend.schemas.common import Page
from backend.services.booking import conflict, now

MAX_INVENTORY = 1000


def get(db, model, row_id, lock=False):
    query = select(model).where(model.id == row_id).execution_options(populate_existing=True)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        from fastapi import HTTPException
        raise HTTPException(404, "Admin record not found")
    return row


def commit(db, publish_event=None):
    try:
        if publish_event is not None:
            db.flush()
            publish_event.booking_enabled = True
        db.commit()
    except IntegrityError:
        db.rollback()
        conflict("invalid_transition", "Configuration conflicts with capacity, identity or screening constraints")


def page(db, query, model, limit, offset):
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.limit(limit).offset(offset)).all()
    return Page(total=total, limit=limit, offset=offset, items=[model.model_validate(row, from_attributes=True) for row in rows])


def frozen(db, *conditions):
    if db.scalar(select(Ticket.id).where(*conditions).limit(1)):
        conflict("invalid_transition", "Issued inventory is immutable. Create a new layout/event; held, sold and cancelled tickets remain in history")


def venue(db, body, row_id=None):
    row = get(db, Venue, row_id, True) if row_id is not None else Venue()
    if row_id is not None:
        frozen(db, Ticket.section_id.in_(select(Section.id).where(Section.venue_id == row.id)))
    for name, value in body.model_dump().items():
        setattr(row, name, value)
    db.add(row); commit(db)
    return b.VenueOut.model_validate(row, from_attributes=True)


def section(db, body, venue_id=None, row_id=None):
    original = get(db, Section, row_id) if row_id is not None else None
    parent_id = original.venue_id if original else venue_id
    get(db, Venue, parent_id, True)
    row = get(db, Section, row_id, True) if original else Section(venue_id=parent_id)
    if original:
        frozen(db, Ticket.section_id == row.id)
    for name, value in body.model_dump().items():
        setattr(row, name, value)
    db.add(row); commit(db)
    return b.SectionOut.model_validate(row, from_attributes=True)


def seat(db, body, section_id=None, row_id=None):
    original = get(db, Seat, row_id) if row_id is not None else None
    parent = get(db, Section, original.section_id if original else section_id)
    get(db, Venue, parent.venue_id, True)
    get(db, Section, parent.id, True)
    frozen(db, Ticket.section_id == parent.id)
    row = get(db, Seat, row_id) if original else Seat(section_id=parent.id)
    row.row_number, row.seat_number = body.row_number, body.seat_number
    db.add(row); commit(db)
    return b.SeatOut.model_validate(row, from_attributes=True)


def lock_event(db, event_id):
    original = get(db, Event, event_id)
    venue_id = original.venue_id
    get(db, Venue, venue_id, True)
    row = get(db, Event, event_id, True)
    if row.venue_id != venue_id:
        conflict("invalid_transition", "Event changed; refresh before editing")
    return row


def event(db, body, row_id=None):
    if row_id is None:
        get(db, Venue, body.venue_id, True)
        row = Event(status="scheduled", time_tba=False)
    else:
        original_venue = get(db, Event, row_id).venue_id
        for venue_id in sorted({original_venue, body.venue_id}):
            get(db, Venue, venue_id, True)
        row = get(db, Event, row_id, True)
        if row.venue_id != original_venue:
            conflict("invalid_transition", "Event changed; refresh before editing")
        frozen(db, Ticket.event_id == row.id)
        if row.venue_id != body.venue_id and db.scalar(select(EventSection.event_id).where(EventSection.event_id == row.id).limit(1)):
            conflict("invalid_transition", "Configured event sections must remain at their venue")
        row.ends_at = None
    for name, value in body.model_dump().items():
        setattr(row, name, value)
    row.time_tba = False
    db.add(row); commit(db)
    return b.BookingEventOut.model_validate(row, from_attributes=True)


def price(db, event_id, body):
    row = lock_event(db, event_id)
    frozen(db, Ticket.event_id == row.id)
    section = get(db, Section, body.section_id, True)
    if section.venue_id != row.venue_id:
        conflict("invalid_transition", "Section belongs to another venue")
    allocation = db.get(EventSection, (row.id, section.id))
    if allocation is None:
        allocation = EventSection(event_id=row.id, section_id=section.id, venue_id=row.venue_id)
    allocation.price = body.price
    db.add(allocation); commit(db)
    return body


def publish(db, event_id):
    row = lock_event(db, event_id)
    if row.booking_enabled:
        return b.BookingEventOut.model_validate(row, from_attributes=True)
    venue = db.get(Venue, row.venue_id)
    if (row.starts_at <= now() or row.status not in ("scheduled", "rescheduled") or not row.event_type
            or not row.max_tickets_per_user or row.resale_enabled is None or not row.timezone or row.time_tba
            or not venue.address or not venue.capacity):
        conflict("not_configured", "A future event, explicit policies and complete venue are required")
    rows = db.execute(select(Section, EventSection).join(EventSection, EventSection.section_id == Section.id)
                      .where(EventSection.event_id == row.id).order_by(Section.id).with_for_update()).all()
    if not rows or sum(section.capacity for section, _ in rows) > MAX_INVENTORY:
        conflict("not_configured", "Allocate sections first; generated inventory is limited to 1000 tickets per event")
    layouts = []
    for section, allocation in rows:
        seats = db.scalars(select(Seat).where(Seat.section_id == section.id).order_by(Seat.id)).all()
        if section.section_type == "assigned" and len(seats) != section.capacity:
            conflict("not_configured", "Every assigned section needs exactly its capacity in labelled seats")
        issued = db.scalars(select(Ticket).where(Ticket.event_id == row.id, Ticket.section_id == section.id)).all()
        if any(ticket.price != allocation.price for ticket in issued):
            conflict("not_configured", "Existing ticket prices must match the allocation; issued quotes cannot be repriced")
        layouts.append((section, allocation, seats, issued))
    for section, allocation, seats, issued in layouts:
        if section.section_type == "assigned":
            existing = {ticket.seat_id for ticket in issued}
            units = [Ticket(event_id=row.id, section_id=section.id, seat_id=seat.id, price=allocation.price)
                     for seat in seats if seat.id not in existing]
        else:
            units = [Ticket(event_id=row.id, section_id=section.id, price=allocation.price)
                     for _ in range(section.capacity - len(issued))]
        db.add_all(units)
    commit(db, publish_event=row)
    return b.BookingEventOut.model_validate(row, from_attributes=True)


def theater_link(db, theater_id, body):
    get(db, Venue, body.venue_id, True)
    theater = get(db, Theater, theater_id, True)
    if theater.venue_id is not None and theater.venue_id != body.venue_id:
        conflict("invalid_transition", "Theater venue links are fixed once configured")
    theater.venue_id = body.venue_id
    commit(db)
    return body


def screening_link(db, showtime_id, body):
    show = get(db, Showtime, showtime_id)
    event_ids = sorted({body.event_id, *([show.event_id] if show.event_id is not None else [])})
    for venue_id in sorted({get(db, Event, event_id).venue_id for event_id in event_ids}):
        get(db, Venue, venue_id, True)
    for event_id in event_ids:
        get(db, Event, event_id, True)
        frozen(db, Ticket.event_id == event_id)
    show = get(db, Showtime, showtime_id, True)
    row = get(db, Event, body.event_id)
    if row.event_type != "movie" or show.starts_at != row.starts_at or db.get(Theater, show.theater_id).venue_id != row.venue_id:
        conflict("invalid_transition", "Screening must match a movie event's venue and exact start time")
    show.event_id = row.id
    commit(db)
    return body


def screenings(db, limit, offset):
    query = select(Showtime, Movie.title, Theater).join(Movie, Movie.id == Showtime.movie_id).join(Theater, Theater.id == Showtime.theater_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Showtime.starts_at.desc(), Showtime.id).limit(limit).offset(offset)).all()
    return Page(total=total, limit=limit, offset=offset, items=[b.AdminScreeningOut(id=s.id, title=title,
                theater_id=t.id, theater_name=t.name, venue_id=t.venue_id, event_id=s.event_id, starts_at=s.starts_at) for s, title, t in rows])


def reports(db, start, end, limit, offset):
    if end <= start:
        from fastapi import HTTPException
        raise HTTPException(422, "Report end must be after start")
    resale = select(OrderItem.id).where(OrderItem.order_id == BookingOrder.id, OrderItem.resale_id.is_not(None)).exists()
    completed = BookingOrder.status == "completed"
    query = select(BookingOrder.event_id,
        func.count().filter(completed, ~resale).label("completed_primary_orders"),
        func.count().filter(completed, resale).label("completed_resale_orders"),
        func.coalesce(func.sum(BookingOrder.total_amount).filter(completed, ~resale), 0).label("primary_amount"),
        func.coalesce(func.sum(BookingOrder.total_amount).filter(completed, resale), 0).label("resale_amount"),
        func.count().filter(BookingOrder.status == "failed").label("failed_orders"),
        func.count().filter(BookingOrder.status == "cancelled").label("cancelled_orders"),
        func.count().filter(BookingOrder.status == "pending").label("pending_orders"),
    ).where(BookingOrder.created_at >= start, BookingOrder.created_at < end).group_by(BookingOrder.event_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(BookingOrder.event_id).limit(limit).offset(offset)).mappings().all()
    return Page(total=total, limit=limit, offset=offset, items=[b.ReportRow(**row) for row in rows])
