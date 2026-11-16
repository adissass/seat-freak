from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.api.deps import DB, CurrentUser
from backend.models import Event, Order, Showtime, TicketListing, current_listings
from backend.schemas.activity import OrderIn, OrderOut

router = APIRouter(prefix="/orders", tags=["orders"])


def _query():
    listing = selectinload(Order.listing)
    return select(Order).options(
        listing.selectinload(TicketListing.event),
        listing.selectinload(TicketListing.showtime).selectinload(Showtime.movie),
        listing.selectinload(TicketListing.showtime).selectinload(Showtime.theater),
    )


def _out(order: Order) -> OrderOut:
    listing = order.listing
    if listing.event:
        kind, name, starts = "event", listing.event.name, listing.event.starts_at
    else:
        show = listing.showtime
        kind, name, starts = "showtime", f"{show.movie.title} @ {show.theater.name} ({show.format})", show.starts_at
    return OrderOut(
        id=order.id, listing_id=listing.id, item_type=kind, item_name=name, starts_at=starts,
        source=listing.source_code, quantity=order.quantity, unit_price=order.unit_price,
        total_price=order.unit_price * order.quantity, currency=order.currency, status=order.status,
        created_at=order.created_at,
    )


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(body: OrderIn, user: CurrentUser, db: DB) -> OrderOut:
    listing = db.scalar(
        select(TicketListing).where(
            TicketListing.id == body.listing_id,
            TicketListing.id.in_(select(current_listings.c.id)),
        )
    )
    if listing is None:
        raise HTTPException(404, "Listing not found or no longer the current price")
    now = datetime.now(UTC)
    if listing.event_id:
        event = db.get(Event, listing.event_id)
        if event.has_started(now) or event.status == "cancelled":
            raise HTTPException(409, "This event is no longer available")
    elif db.get(Showtime, listing.showtime_id).starts_at <= now:
        raise HTTPException(409, "This showtime has already started")
    order = Order(user_id=user.id, listing_id=listing.id, quantity=body.quantity,
                  unit_price=listing.min_price, currency=listing.currency, status="confirmed")
    db.add(order)
    db.commit()
    return _out(db.scalar(_query().where(Order.id == order.id)))


@router.get("", response_model=list[OrderOut])
def list_orders(user: CurrentUser, db: DB) -> list[OrderOut]:
    rows = db.scalars(_query().where(Order.user_id == user.id).order_by(Order.created_at.desc(), Order.id.desc()))
    return [_out(o) for o in rows]
