"""Every booking configuration/report route requires server-side admin authorization."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy import select

from backend.api.deps import DB, admin_user
from backend.models import Event, EventSection, Seat, Section, Venue
from backend.schemas import booking as b
from backend.schemas.common import MAX_OFFSET, Page, PathId
from backend.services import booking_admin as service

router = APIRouter(prefix="/admin/booking", tags=["booking admin"], dependencies=[Depends(admin_user)])
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=MAX_OFFSET)]


@router.get("/venues", response_model=Page[b.VenueOut])
def venues(db: DB, limit: Limit = 20, offset: Offset = 0):
    return service.page(db, select(Venue).order_by(Venue.id), b.VenueOut, limit, offset)


@router.post("/venues", response_model=b.VenueOut, status_code=201)
def create_venue(body: b.VenueIn, db: DB):
    return service.venue(db, body)


@router.patch("/venues/{venue_id}", response_model=b.VenueOut)
def edit_venue(venue_id: PathId, body: b.VenueIn, db: DB):
    return service.venue(db, body, venue_id)


@router.get("/venues/{venue_id}/sections", response_model=Page[b.SectionOut])
def sections(venue_id: PathId, db: DB, limit: Limit = 20, offset: Offset = 0):
    service.get(db, Venue, venue_id)
    return service.page(db, select(Section).where(Section.venue_id == venue_id).order_by(Section.id), b.SectionOut, limit, offset)


@router.post("/venues/{venue_id}/sections", response_model=b.SectionOut, status_code=201)
def create_section(venue_id: PathId, body: b.SectionIn, db: DB):
    return service.section(db, body, venue_id=venue_id)


@router.patch("/sections/{section_id}", response_model=b.SectionOut)
def edit_section(section_id: PathId, body: b.SectionIn, db: DB):
    return service.section(db, body, row_id=section_id)


@router.get("/sections/{section_id}/seats", response_model=Page[b.SeatOut])
def seats(section_id: PathId, db: DB, limit: Limit = 20, offset: Offset = 0):
    service.get(db, Section, section_id)
    return service.page(db, select(Seat).where(Seat.section_id == section_id).order_by(Seat.id), b.SeatOut, limit, offset)


@router.post("/sections/{section_id}/seats", response_model=b.SeatOut, status_code=201)
def create_seat(section_id: PathId, body: b.SeatIn, db: DB):
    return service.seat(db, body, section_id=section_id)


@router.patch("/seats/{seat_id}", response_model=b.SeatOut)
def edit_seat(seat_id: PathId, body: b.SeatIn, db: DB):
    return service.seat(db, body, row_id=seat_id)


@router.get("/events", response_model=Page[b.BookingEventOut])
def events(db: DB, limit: Limit = 20, offset: Offset = 0):
    return service.page(db, select(Event).order_by(Event.id), b.BookingEventOut, limit, offset)


@router.post("/events", response_model=b.BookingEventOut, status_code=201)
def create_event(body: b.BookingEventIn, db: DB):
    return service.event(db, body)


@router.get("/events/{event_id}", response_model=b.BookingEventOut)
def event(event_id: PathId, db: DB):
    return service.get(db, Event, event_id)


@router.patch("/events/{event_id}", response_model=b.BookingEventOut)
def edit_event(event_id: PathId, body: b.BookingEventIn, db: DB):
    return service.event(db, body, event_id)


@router.get("/events/{event_id}/sections", response_model=Page[b.EventSectionIn])
def allocations(event_id: PathId, db: DB, limit: Limit = 20, offset: Offset = 0):
    service.get(db, Event, event_id)
    return service.page(db, select(EventSection).where(EventSection.event_id == event_id).order_by(EventSection.section_id), b.EventSectionIn, limit, offset)


@router.put("/events/{event_id}/sections", response_model=b.EventSectionIn)
def allocate(event_id: PathId, body: b.EventSectionIn, db: DB):
    return service.price(db, event_id, body)


@router.post("/events/{event_id}/publish", response_model=b.BookingEventOut)
def publish(event_id: PathId, db: DB):
    return service.publish(db, event_id)


@router.get("/screenings", response_model=Page[b.AdminScreeningOut])
def screenings(db: DB, limit: Limit = 20, offset: Offset = 0):
    return service.screenings(db, limit, offset)


@router.put("/theaters/{theater_id}/venue", response_model=b.TheaterLinkIn)
def theater(theater_id: PathId, body: b.TheaterLinkIn, db: DB):
    return service.theater_link(db, theater_id, body)


@router.put("/showtimes/{showtime_id}/event", response_model=b.ScreeningLinkIn)
def screening(showtime_id: PathId, body: b.ScreeningLinkIn, db: DB):
    return service.screening_link(db, showtime_id, body)


@router.get("/reports", response_model=Page[b.ReportRow])
def reports(db: DB, start: AwareDatetime, end: AwareDatetime, limit: Limit = 20, offset: Offset = 0):
    return service.reports(db, start, end, limit, offset)
