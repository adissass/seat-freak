"""HTTP interface to the local booking service."""
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Response

from backend.api.deps import DB, CurrentUser
from backend.schemas import booking as b
from backend.schemas.common import MAX_OFFSET, DbId, Page, PathId
from backend.services import booking

router = APIRouter(prefix="/booking", tags=["booking"])


@router.get("/resales", response_model=Page[b.ResaleOut])
def resales(db: DB, event_id: DbId | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 20,
            offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0):
    return booking.resales(db, event_id, limit, offset)


@router.get("/resales/mine", response_model=Page[b.ResaleOut])
def my_resales(user: CurrentUser, db: DB, limit: Annotated[int, Query(ge=1, le=100)] = 20,
               offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0):
    return booking.resales(db, None, limit, offset, user.id)


@router.get("/resales/{resale_id}", response_model=b.ResaleOut)
def resale(resale_id: PathId, db: DB):
    return booking.public_resale(db, resale_id)


@router.post("/resales", response_model=b.ResaleOut, status_code=201)
def create_resale(body: b.ResaleIn, user: CurrentUser, db: DB):
    return booking.create_resale(db, user.id, body)


@router.patch("/resales/{resale_id}", response_model=b.ResaleOut)
def edit_resale(resale_id: PathId, body: b.ResalePriceIn, user: CurrentUser, db: DB):
    return booking.change_resale(db, user.id, resale_id, body.price)


@router.post("/resales/{resale_id}/cancel", response_model=b.ResaleOut)
def cancel_resale(resale_id: PathId, user: CurrentUser, db: DB):
    return booking.change_resale(db, user.id, resale_id)


@router.get("/events/{event_id}/inventory", response_model=b.InventoryOut)
def inventory(event_id: PathId, db: DB):
    return booking.inventory(db, event_id)


@router.post("/holds", response_model=b.HoldsOut, status_code=201)
def acquire(body: b.HoldRequest, user: CurrentUser, db: DB):
    return booking.acquire(db, user.id, body.root)


@router.get("/holds", response_model=b.HoldsOut)
def read_holds(user: CurrentUser, db: DB, hold_ids: Annotated[list[DbId], Query(min_length=1, max_length=100)]):
    if len(hold_ids) != len(set(hold_ids)):
        raise HTTPException(422, detail=[{"loc": ["query", "hold_ids"], "msg": "IDs must be distinct positive 64-bit integers", "type": "value_error"}])
    return booking.read_holds(db, user.id, hold_ids)


@router.post("/holds/release", response_model=b.HoldsOut)
def release(body: b.HoldIdsIn, user: CurrentUser, db: DB):
    return booking.read_holds(db, user.id, body.hold_ids, release=True)


@router.post("/orders", response_model=b.BookingOrderOut, status_code=201, responses={200: {"model": b.BookingOrderOut}})
def confirm(body: b.ConfirmBookingIn, user: CurrentUser, db: DB, response: Response,
            key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\x21-\x7E]+$")]):
    order, replay = booking.confirm(db, user.id, body, key)
    if replay:
        response.status_code = 200
    return order


@router.get("/orders", response_model=Page[b.BookingOrderOut])
def orders(user: CurrentUser, db: DB, limit: Annotated[int, Query(ge=1, le=100)] = 20,
           offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0):
    return booking.orders(db, user.id, limit, offset)


@router.get("/orders/{order_id}", response_model=b.BookingOrderOut)
def order(order_id: PathId, user: CurrentUser, db: DB):
    return booking.order_out(db, booking.get_order(db, user.id, order_id))


@router.post("/orders/{order_id}/cancel", response_model=b.BookingOrderOut)
def cancel(order_id: PathId, user: CurrentUser, db: DB):
    return booking.cancel(db, user.id, order_id)


@router.get("/tickets", response_model=Page[b.OwnedTicketOut])
def tickets(user: CurrentUser, db: DB, limit: Annotated[int, Query(ge=1, le=100)] = 20,
            offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0):
    return booking.tickets(db, user.id, limit, offset)


@router.get("/tickets/{ticket_id}", response_model=b.OwnedTicketOut)
def ticket(ticket_id: PathId, user: CurrentUser, db: DB):
    return booking.get_ticket(db, user.id, ticket_id)
