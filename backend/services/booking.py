"""Atomic local inventory and booking lifecycle."""
import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import (
    BookingOrder,
    Event,
    EventSection,
    OrderItem,
    Payment,
    Resale,
    ReserveSeat,
    Seat,
    Section,
    Showtime,
    Theater,
    Ticket,
    User,
)
from backend.models.events import valid_timezone
from backend.schemas import booking as b
from backend.schemas.common import Page


def conflict(code: str, message: str):
    raise HTTPException(409, detail={"code": code, "message": message})


def now():
    return datetime.now(UTC)


def simulate_payment() -> bool:
    return True


def lock_user(db: Session, user_id: int):
    db.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))


def event_state(db: Session, event: Event, time: datetime):
    venue = event.venue
    show = db.scalar(select(Showtime).where(Showtime.event_id == event.id))
    configured = (event.booking_enabled and event.event_type and event.max_tickets_per_user and
                  event.resale_enabled is not None and valid_timezone(event.timezone) and not event.time_tba and
                  venue.name.strip() and venue.address and venue.address.strip() and venue.city.strip() and venue.capacity and
                  db.scalar(select(func.count()).select_from(Ticket).where(Ticket.event_id == event.id)))
    if event.event_type == "movie":
        configured = configured and show and db.get(Theater, show.theater_id).venue_id == event.venue_id and show.starts_at == event.starts_at
    elif show:
        configured = False
    if not configured:
        return "unconfigured", "not_configured"
    if event.starts_at <= time:
        return "unavailable", "event_started"
    if event.status not in ("scheduled", "rescheduled"):
        return "unavailable", "event_not_sellable"
    return "bookable", None


def get_event(db, event_id):
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(404, "Event not found")
    return event


def require_event(db, event_id):
    event = db.scalar(select(Event).where(Event.id == event_id).with_for_update(read=True).execution_options(populate_existing=True))
    if event is None:
        raise HTTPException(404, "Event not found")
    time = now()
    state, reason = event_state(db, event, time)
    if state != "bookable":
        conflict("not_configured" if state == "unconfigured" else "event_unavailable", reason)
    return event, time


def active_holds(db, ticket_ids, time):
    return db.scalars(select(ReserveSeat).where(ReserveSeat.ticket_id.in_(ticket_ids), ReserveSeat.status == "active")).all()


def quota(db, user_id, event_id, time):
    sold = db.scalar(select(func.count()).select_from(Ticket).where(Ticket.owner_id == user_id, Ticket.event_id == event_id, Ticket.status == "sold"))
    held = db.scalar(select(func.count()).select_from(ReserveSeat).join(Ticket, Ticket.id == ReserveSeat.ticket_id).where(
        ReserveSeat.user_id == user_id, Ticket.event_id == event_id, ReserveSeat.status == "active", ReserveSeat.expires_at > time))
    return sold + held


def inventory(db, event_id):
    time = now()
    event = get_event(db, event_id)
    state, reason = event_state(db, event, time)
    sections = []
    rows = db.execute(select(Section, EventSection).join(EventSection, EventSection.section_id == Section.id).where(EventSection.event_id == event_id).order_by(Section.id)).all()
    for section, allocation in rows:
        tickets = db.scalars(select(Ticket).where(Ticket.event_id == event_id, Ticket.section_id == section.id).order_by(Ticket.id)).all()
        held = {h.ticket_id for h in active_holds(db, [t.id for t in tickets], time) if h.expires_at > time}
        seats = []
        for ticket in tickets:
            if ticket.seat_id is not None:
                seat = db.get(Seat, ticket.seat_id)
                seats.append(b.SeatAvailability(ticket_id=ticket.id, seat_id=seat.id, row_number=seat.row_number,
                    seat_number=seat.seat_number, price=ticket.price, availability="held" if ticket.id in held else ticket.status))
        sections.append(b.InventorySection(section_id=section.id, name=section.name, section_type=section.section_type,
            capacity=section.capacity, price=allocation.price, available_quantity=sum(t.status == "available" and t.id not in held for t in tickets), seats=seats))
    if state == "bookable" and not any(s.available_quantity for s in sections):
        state, reason = "unavailable", "inventory_empty"
    return b.InventoryOut(event_id=event_id, booking_state=state, reason=reason, max_tickets_per_user=event.max_tickets_per_user,
        resale_enabled=event.resale_enabled, server_time=time, sections=sections)


def holds_out(db, holds, time):
    tickets = {t.id: t for t in db.scalars(select(Ticket).where(Ticket.id.in_([h.ticket_id for h in holds])))}
    return b.HoldsOut(server_time=time, holds=[b.HoldOut(id=h.id, ticket_id=h.ticket_id, event_id=tickets[h.ticket_id].event_id,
        section_id=tickets[h.ticket_id].section_id, resale_id=h.resale_id, quoted_price=h.quoted_price,
        expires_at=h.expires_at, status="expired" if h.status == "active" and h.expires_at <= time else h.status) for h in holds])


def owned_holds(db, user_id, ids):
    holds = db.scalars(select(ReserveSeat).where(ReserveSeat.id.in_(ids), ReserveSeat.user_id == user_id).order_by(ReserveSeat.id)).all()
    if len(holds) != len(ids):
        raise HTTPException(404, "Holds not found")
    return holds


def lock_tickets(db, ids):
    return db.scalars(select(Ticket).where(Ticket.id.in_(ids)).order_by(Ticket.id).with_for_update().execution_options(populate_existing=True)).all()


def acquire(db, user_id, request):
    if request.kind == "resale":
        return acquire_resale(db, user_id, request.resale_id)
    lock_user(db, user_id)
    if request.kind == "assigned":
        tickets = lock_tickets(db, request.ticket_ids)
        if len(tickets) != len(request.ticket_ids):
            conflict("selection_unavailable", "Selection unavailable")
    else:
        # Lock all GA units in deterministic order so waiters see the committed state.
        ids = db.scalars(select(Ticket.id).where(Ticket.event_id == request.event_id, Ticket.section_id == request.section_id).order_by(Ticket.id)).all()
        tickets = lock_tickets(db, ids)
    event, time = require_event(db, request.event_id)
    all_holds = active_holds(db, [t.id for t in tickets], time)
    occupied = {h.ticket_id for h in all_holds if h.expires_at > time}
    eligible = []
    for ticket in tickets:
        section = db.get(Section, ticket.section_id)
        if (ticket.event_id == event.id and section.section_type == request.kind and ticket.status == "available"
                and ticket.owner_id is None and ticket.id not in occupied and
                ((request.kind == "assigned") == (ticket.seat_id is not None))):
            eligible.append(ticket)
    count = len(request.ticket_ids) if request.kind == "assigned" else request.quantity
    if len(eligible) < count:
        conflict("selection_unavailable", "Selection unavailable")
    if quota(db, user_id, event.id, time) + count > event.max_tickets_per_user:
        conflict("limit_exceeded", "Purchase limit exceeded")
    for hold in all_holds:
        if hold.expires_at <= time:
            hold.status = "expired"
    db.flush()
    holds = [ReserveSeat(user_id=user_id, ticket_id=t.id, quoted_price=t.price, expires_at=time + timedelta(minutes=5), status="active") for t in eligible[:count]]
    db.add_all(holds)
    db.commit()
    return holds_out(db, holds, time)


def read_holds(db, user_id, ids, release=False):
    lock_user(db, user_id) if release else None
    holds = owned_holds(db, user_id, ids)
    if release:
        lock_tickets(db, [h.ticket_id for h in holds])
    time = now()
    if release:
        for hold in holds:
            if hold.status == "active":
                hold.status = "expired" if hold.expires_at <= time else "cancelled"
        db.commit()
    return holds_out(db, holds, time)


def order_out(db, order):
    rows = db.execute(select(OrderItem, Ticket).join(Ticket, Ticket.id == OrderItem.ticket_id).where(OrderItem.order_id == order.id).order_by(OrderItem.id)).all()
    payment = db.scalar(select(Payment).where(Payment.order_id == order.id))
    return b.BookingOrderOut(id=order.id, event_id=order.event_id, status=order.status, total_amount=order.total_amount,
        created_at=order.created_at, items=[b.OrderItemOut(ticket_id=t.id, section_id=t.section_id, seat_id=t.seat_id,
            resale_id=i.resale_id, price=i.price) for i, t in rows], payment=b.PaymentOut.model_validate(payment, from_attributes=True) if payment else None)


def confirm(db, user_id, body, key):
    fingerprint = hashlib.sha256(json.dumps({"hold_ids": sorted(body.hold_ids), "payment_method": body.payment_method}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    sellers = db.scalars(select(Resale.seller_id).join(ReserveSeat, ReserveSeat.resale_id == Resale.id).where(
        ReserveSeat.id.in_(body.hold_ids), ReserveSeat.user_id == user_id)).all()
    for participant in sorted({user_id, *sellers}):
        lock_user(db, participant)
    order = db.scalar(select(BookingOrder).where(BookingOrder.user_id == user_id, BookingOrder.idempotency_key == key))
    if order:
        if order.request_fingerprint != fingerprint:
            conflict("idempotency_conflict", "Idempotency key reused")
        return order_out(db, order), True
    holds = owned_holds(db, user_id, body.hold_ids)
    tickets = lock_tickets(db, [h.ticket_id for h in holds])
    events = {t.event_id for t in tickets}
    if len(events) != 1:
        conflict("selection_unavailable", "One event per order")
    event, time = require_event(db, events.pop())
    if any(h.status != "active" or h.expires_at <= time for h in holds):
        conflict("hold_expired", "Hold is no longer active")
    by_ticket = {t.id: t for t in tickets}
    resale_holds = [h for h in holds if h.resale_id is not None]
    offer = None
    if resale_holds:
        if len(holds) != 1:
            conflict("selection_unavailable", "One resale ticket per order")
        offer = get_offer(db, resale_holds[0].resale_id)
        resale_ready(offer, tickets[0], event, user_id)
        if offer.price != holds[0].quoted_price:
            conflict("offer_changed", "Resale quote changed")
    else:
        if any(by_ticket[h.ticket_id].status != "available" or by_ticket[h.ticket_id].owner_id is not None for h in holds):
            conflict("selection_unavailable", "Selection changed")
        if any(by_ticket[h.ticket_id].price != h.quoted_price for h in holds):
            conflict("offer_changed", "Quoted price changed")
    if quota(db, user_id, event.id, time) > event.max_tickets_per_user:
        conflict("limit_exceeded", "Purchase limit exceeded")
    total = sum((h.quoted_price for h in holds), Decimal("0"))
    if not total.is_finite() or total > Decimal("99999999.99"):
        conflict("selection_unavailable", "Total exceeds supported amount")
    success = simulate_payment()
    order = BookingOrder(user_id=user_id, event_id=event.id, total_amount=total, currency="USD", status="completed" if success else "failed", idempotency_key=key, request_fingerprint=fingerprint)
    db.add(order)
    db.flush()
    for hold in holds:
        db.add(OrderItem(order_id=order.id, event_id=event.id, ticket_id=hold.ticket_id, resale_id=hold.resale_id, price=hold.quoted_price))
        hold.status = "completed" if success else "cancelled"
        if success:
            by_ticket[hold.ticket_id].status = "sold"
            by_ticket[hold.ticket_id].owner_id = user_id
    if success and offer is not None:
        offer.status = "sold"
    db.add(Payment(order_id=order.id, amount=total, status="succeeded" if success else "failed", payment_method="simulated"))
    db.commit()
    return order_out(db, order), False


def get_order(db, user_id, order_id):
    order = db.scalar(select(BookingOrder).where(BookingOrder.id == order_id, BookingOrder.user_id == user_id))
    if order is None:
        raise HTTPException(404, "Order not found")
    return order


def orders(db, user_id, limit, offset):
    query = select(BookingOrder).where(BookingOrder.user_id == user_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(BookingOrder.id.desc()).limit(limit).offset(offset)).all()
    return Page(total=total, limit=limit, offset=offset, items=[order_out(db, row) for row in rows])


def ticket_out(db, ticket):
    event = db.get(Event, ticket.event_id)
    section = db.get(Section, ticket.section_id)
    seat = db.get(Seat, ticket.seat_id) if ticket.seat_id else None
    return b.OwnedTicketOut(id=ticket.id, event_id=event.id, event_name=event.name, starts_at=event.starts_at,
        timezone=valid_timezone(event.timezone) or "UTC", venue_name=event.venue.name, section_id=section.id, section_name=section.name,
        seat_id=ticket.seat_id, row_number=seat.row_number if seat else None, seat_number=seat.seat_number if seat else None,
        status=ticket.status, resale_enabled=event.resale_enabled is True)


def get_ticket(db, user_id, ticket_id):
    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id, Ticket.owner_id == user_id, Ticket.status.in_(["sold", "cancelled"])))
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    return ticket_out(db, ticket)


def tickets(db, user_id, limit, offset):
    query = select(Ticket).where(Ticket.owner_id == user_id, Ticket.status.in_(["sold", "cancelled"]))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Ticket.id.desc()).limit(limit).offset(offset)).all()
    return Page(total=total, limit=limit, offset=offset, items=[ticket_out(db, row) for row in rows])


def cancel(db, user_id, order_id):
    lock_user(db, user_id)
    order = get_order(db, user_id, order_id)
    ids = db.scalars(select(OrderItem.ticket_id).where(OrderItem.order_id == order.id)).all()
    owned = lock_tickets(db, ids)
    if len(owned) != len(ids) or any(t.owner_id != user_id for t in owned):
        conflict("invalid_transition", "All tickets must still be owned")
    if order.status == "cancelled":
        return order_out(db, order)
    event = db.scalar(select(Event).where(Event.id == order.event_id).with_for_update(read=True).execution_options(populate_existing=True))
    time = now()
    if order.status != "completed" or event.starts_at <= time:
        conflict("invalid_transition", "Order cannot be cancelled")
    if db.scalar(select(Resale.id).where(Resale.ticket_id.in_(ids), Resale.status == "active").limit(1)) or any(h.expires_at > time for h in active_holds(db, ids, time)):
        conflict("invalid_transition", "Tickets have active offers or holds")
    order.status = "cancelled"
    for ticket in owned:
        ticket.status = "cancelled"
    db.commit()
    return order_out(db, order)


def get_offer(db, resale_id):
    offer = db.scalar(select(Resale).where(Resale.id == resale_id).execution_options(populate_existing=True))
    if offer is None:
        raise HTTPException(404, "Resale offer not found")
    return offer


def resale_ready(offer, ticket, event, buyer_id):
    if not event.resale_enabled:
        conflict("event_unavailable", "Resale is not enabled for this event")
    if offer.status != "active" or ticket.status != "sold" or ticket.owner_id != offer.seller_id:
        conflict("selection_unavailable", "Resale offer is no longer available")
    if buyer_id == offer.seller_id:
        conflict("invalid_transition", "You cannot buy your own ticket")


def acquire_resale(db, user_id, resale_id):
    offer = get_offer(db, resale_id)
    for participant in sorted({user_id, offer.seller_id}):
        lock_user(db, participant)
    ticket = lock_tickets(db, [offer.ticket_id])[0]
    event, time = require_event(db, ticket.event_id)
    offer = get_offer(db, resale_id)
    resale_ready(offer, ticket, event, user_id)
    holds = active_holds(db, [ticket.id], time)
    if any(h.expires_at > time for h in holds):
        conflict("selection_unavailable", "Resale ticket is held by another buyer")
    if quota(db, user_id, event.id, time) + 1 > event.max_tickets_per_user:
        conflict("limit_exceeded", "Purchase limit exceeded")
    for hold in holds:
        hold.status = "expired"
    db.flush()
    hold = ReserveSeat(user_id=user_id, ticket_id=ticket.id, resale_id=offer.id, quoted_price=offer.price,
                       expires_at=time + timedelta(minutes=5), status="active")
    db.add(hold)
    db.commit()
    return holds_out(db, [hold], time)


def resale_out(db, offer):
    ticket = db.get(Ticket, offer.ticket_id)
    return b.ResaleOut(id=offer.id, ticket_id=ticket.id, event_id=ticket.event_id, section_id=ticket.section_id,
                      seat_id=ticket.seat_id, seller_id=offer.seller_id, price=offer.price, status=offer.status,
                      created_at=offer.created_at)


def resale_query(user_id=None):
    query = select(Resale).join(Ticket, Ticket.id == Resale.ticket_id).join(Event, Event.id == Ticket.event_id)
    if user_id is not None:
        return query.where(Resale.seller_id == user_id)
    time = now()
    occupied = select(ReserveSeat.id).where(ReserveSeat.ticket_id == Ticket.id, ReserveSeat.status == "active",
                                           ReserveSeat.expires_at > time).exists()
    return query.where(Resale.status == "active", Ticket.status == "sold", Ticket.owner_id == Resale.seller_id,
                       Event.booking_enabled.is_(True), Event.resale_enabled.is_(True), Event.starts_at > time,
                       Event.status.in_(["scheduled", "rescheduled"]), ~occupied)


def resales(db, event_id, limit, offset, user_id=None):
    query = resale_query(user_id)
    if event_id is not None:
        query = query.where(Ticket.event_id == event_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Resale.id.desc()).limit(limit).offset(offset)).all()
    return Page(total=total, limit=limit, offset=offset, items=[resale_out(db, row) for row in rows])


def public_resale(db, resale_id):
    offer = db.scalar(resale_query().where(Resale.id == resale_id))
    if offer is None:
        raise HTTPException(404, "Resale offer not found")
    return resale_out(db, offer)


def create_resale(db, user_id, body):
    lock_user(db, user_id)
    tickets = lock_tickets(db, [body.ticket_id])
    if not tickets or tickets[0].owner_id != user_id:
        raise HTTPException(404, "Owned ticket not found")
    ticket = tickets[0]
    event, time = require_event(db, ticket.event_id)
    if not event.resale_enabled or ticket.status != "sold":
        conflict("invalid_transition", "This ticket cannot be resold")
    if any(h.expires_at > time for h in active_holds(db, [ticket.id], time)) or db.scalar(
        select(Resale.id).where(Resale.ticket_id == ticket.id, Resale.status == "active").limit(1)):
        conflict("invalid_transition", "Ticket already has an active offer or hold")
    offer = Resale(seller_id=user_id, ticket_id=ticket.id, price=body.price, status="active")
    db.add(offer)
    db.commit()
    return resale_out(db, offer)


def change_resale(db, user_id, resale_id, price=None):
    lock_user(db, user_id)
    offer = get_offer(db, resale_id)
    if offer.seller_id != user_id:
        raise HTTPException(404, "Resale offer not found")
    ticket = lock_tickets(db, [offer.ticket_id])[0]
    event, time = require_event(db, ticket.event_id)
    offer = get_offer(db, resale_id)
    if ticket.owner_id != user_id or ticket.status != "sold" or not event.resale_enabled:
        conflict("invalid_transition", "You no longer own a resellable ticket")
    if any(h.expires_at > time for h in active_holds(db, [ticket.id], time)):
        conflict("selection_unavailable", "A buyer is holding this ticket")
    if price is None and offer.status == "cancelled":
        return resale_out(db, offer)
    if offer.status != "active":
        conflict("invalid_transition", "This offer is no longer active")
    if price is None:
        offer.status = "cancelled"
    else:
        offer.price = price
    db.commit()
    return resale_out(db, offer)
