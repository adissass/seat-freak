from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.api.deps import DB, CurrentUser
from backend.api.watchlist import get_owned
from backend.config import get_settings
from backend.models import Event, Order, Showtime, TicketListing, available_listings, current_listings
from backend.schemas.activity import OrderIn, OrderOut
from backend.schemas.common import PathId

router = APIRouter(prefix="/orders", tags=["orders"])

IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", pattern=r"^[\x20-\x7E]{1,128}$",
           description="Client-generated key; retries with the same key and body return the original order"),
]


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
        timezone, time_tba = listing.event.timezone, listing.event.time_tba
    else:
        show = listing.showtime
        kind, name, starts = "showtime", f"{show.movie.title} @ {show.theater.name} ({show.format})", show.starts_at
        timezone, time_tba = get_settings().local_timezone, False
    return OrderOut(
        id=order.id, listing_id=listing.id, item_type=kind, item_name=name, starts_at=starts,
        source=listing.source_code, quantity=order.quantity, unit_price=order.unit_price,
        total_price=order.unit_price * order.quantity, currency=order.currency, status=order.status,
        created_at=order.created_at, timezone=timezone, time_tba=time_tba,
    )


def _replay(db: Session, user_id: int, key: str, body: OrderIn, response: Response) -> OrderOut | None:
    """The order already created with this key, if any; a key reused for a different order is a 409."""
    order = db.scalar(_query().where(Order.user_id == user_id, Order.idempotency_key == key).execution_options(populate_existing=True))
    if order is None:
        return None
    if (order.listing_id, order.quantity) != (body.listing_id, body.quantity):
        raise HTTPException(409, "Idempotency key reused with different order details")
    response.status_code = status.HTTP_200_OK
    return _out(order)


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED,
             responses={200: {"model": OrderOut, "description": "Existing order replayed for this user and key"},
                        409: {"description": "Key reused with different details, or offer unavailable"}})
def create_order(body: OrderIn, user: CurrentUser, db: DB, response: Response, key: IdempotencyKey = None) -> OrderOut:
    if key is not None:
        # Serialize this exact user/key before validation; a hash collision only
        # delays an unrelated request because replay still compares the full key.
        digest = sha256(f"seatfreak.orders:{user.id}:{key}".encode()).digest()
        lock_id = int.from_bytes(digest[:8], byteorder="big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})
    if key is not None and (replayed := _replay(db, user.id, key, body, response)):
        return replayed
    listing = db.scalar(
        select(TicketListing).where(
            TicketListing.id == body.listing_id,
            TicketListing.id.in_(select(current_listings.c.id)),
        )
    )
    if listing is None:
        raise HTTPException(404, "Listing not found or no longer the current price")
    if listing.event_id:
        event = db.get(Event, listing.event_id)
        if event.status == "cancelled" or _started(db, listing):
            raise HTTPException(409, "This event is no longer available")
        if not _seller_available(db, listing):
            raise HTTPException(409, "This seller is no longer selling tickets for this event")
    elif _started(db, listing):
        raise HTTPException(409, "This showtime has already started")
    order = Order(user_id=user.id, listing_id=listing.id, quantity=body.quantity, idempotency_key=key,
                  unit_price=listing.min_price, currency=listing.currency, status="confirmed")
    db.add(order)
    if key is None:
        db.commit()
    else:
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            replayed = _replay(db, user.id, key, body, response)
            if replayed is None:
                raise
            return replayed
    return _out(db.scalar(_query().where(Order.id == order.id)))


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: PathId, user: CurrentUser, db: DB) -> OrderOut:
    order = get_owned(db, Order, order_id, user.id)
    if order.status == "cancelled":
        raise HTTPException(409, "This order is already cancelled")
    if _started(db, order.listing):
        raise HTTPException(409, "This order can no longer be cancelled")
    order.status = "cancelled"
    db.commit()
    return _out(db.scalar(_query().where(Order.id == order.id).execution_options(populate_existing=True)))


def _seller_available(db: Session, listing: TicketListing) -> bool:
    return db.scalar(select(available_listings.c.id).where(available_listings.c.id == listing.id)) is not None


def _started(db: Session, listing: TicketListing) -> bool:
    now = datetime.now(UTC)
    if listing.event_id:
        return db.get(Event, listing.event_id).has_started(now)
    return db.get(Showtime, listing.showtime_id).starts_at <= now


@router.get("", response_model=list[OrderOut])
def list_orders(user: CurrentUser, db: DB) -> list[OrderOut]:
    rows = db.scalars(_query().where(Order.user_id == user.id).order_by(Order.created_at.desc(), Order.id.desc()))
    return [_out(o) for o in rows]
