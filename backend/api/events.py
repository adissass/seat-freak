from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.api.deps import DB
from backend.models import Event, EventPerformer, TicketListing
from backend.models.events import UNAVAILABLE_SALE_STATUSES
from backend.schemas.catalog import EventDetail, EventSourceOut, EventSummary, PerformerOut, PricePoint, VenueOut
from backend.schemas.common import MAX_OFFSET, CleanStr, Page, PathId
from backend.services.queries import current_prices_for_event, search_events

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=Page[EventSummary])
def list_events(
    db: DB,
    q: Annotated[CleanStr | None, Query(max_length=200)] = None,
    city: Annotated[CleanStr | None, Query(max_length=100)] = None,
    state: Annotated[CleanStr | None, Query(max_length=50)] = None,
    start: Annotated[datetime | None, Query(description="defaults to now")] = None,
    end: datetime | None = None,
    category: Annotated[
        CleanStr | None, Query(max_length=100, description="category or parent category name, e.g. Music or Rock")
    ] = None,
    max_price: Annotated[float | None, Query(ge=0)] = None,
    sort: Literal["date", "price"] = "date",
    order: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> Page[EventSummary]:
    total, items = search_events(
        db, q=q, city=city, state=state, start=start or datetime.now(UTC), end=end, category=category,
        max_price=max_price, sort=sort, order=order, limit=limit, offset=offset,
    )
    return Page(total=total, limit=limit, offset=offset, items=items)


@router.get("/{event_id}", response_model=EventDetail)
def get_event(event_id: PathId, db: DB) -> EventDetail:
    event = db.scalar(
        select(Event)
        .where(Event.id == event_id)
        .options(
            selectinload(Event.venue),
            selectinload(Event.category),
            selectinload(Event.sources),
            selectinload(Event.performer_links).selectinload(EventPerformer.performer),
        )
    )
    if event is None:
        raise HTTPException(404, "Event not found")
    current = {p.source: p for p in current_prices_for_event(db, event_id, available_only=False)}
    selling = {s.source_code for s in event.sources if s.sale_status not in UNAVAILABLE_SALE_STATUSES}
    history = db.scalars(
        select(TicketListing)
        .where(TicketListing.event_id == event_id)
        .order_by(TicketListing.fetched_at, TicketListing.source_code)
    ).all()
    category = event.category
    return EventDetail(
        id=event.id, name=event.name, description=event.description, starts_at=event.starts_at, time_tba=event.time_tba,
        timezone=event.timezone, status=event.status,
        category=category.name if category else None,
        parent_category=category.parent.name if category and category.parent else None,
        image_url=event.image_url, venue=VenueOut.model_validate(event.venue),
        performers=[
            PerformerOut(id=link.performer.id, name=link.performer.name,
                         performer_type=link.performer.performer_type, is_headliner=link.is_headliner)
            for link in event.performer_links
        ],
        sources=[
            EventSourceOut(source=s.source_code, external_id=s.external_id, url=s.url, sale_status=s.sale_status,
                           available=s.source_code in selling,
                           fetched_at=s.fetched_at, current_price=current.get(s.source_code))
            for s in event.sources
        ],
        price_history=[
            PricePoint(source=h.source_code, min_price=h.min_price, max_price=h.max_price,
                       currency=h.currency, fetched_at=h.fetched_at)
            for h in history
        ],
    )
