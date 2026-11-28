from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete

from backend.models import EventSection, Seat, Section, Ticket, TicketListing
from backend.services import booking
from backend.tests import factories
from backend.tests.api.conftest import auth


@pytest.fixture
def stock(db, catalog):
    event, venue = catalog["concert"], catalog["moss"]
    venue.address, venue.capacity = "1 Main Street", 5
    event.event_type, event.max_tickets_per_user, event.resale_enabled = "concert", 4, True
    event.timezone = "America/New_York"
    db.flush()
    assigned = Section(venue_id=venue.id, name="Seats", section_type="assigned", capacity=2)
    ga = Section(venue_id=venue.id, name="Floor", section_type="ga", capacity=2)
    db.add_all([assigned, ga]); db.flush()
    for section in (assigned, ga):
        db.add(EventSection(event_id=event.id, section_id=section.id, venue_id=venue.id, price=Decimal("12.50")))
    db.flush()
    seats = [Seat(section_id=assigned.id, row_number="A", seat_number=str(n)) for n in (1, 2)]
    db.add_all(seats); db.flush()
    units = [Ticket(event_id=event.id, section_id=assigned.id, seat_id=s.id, price=Decimal("12.50")) for s in seats]
    units += [Ticket(event_id=event.id, section_id=ga.id, price=Decimal("12.50")) for _ in range(2)]
    db.add_all(units); db.flush()
    event.booking_enabled = True
    db.flush()
    return event, assigned, ga, units


def acquire(client, headers, event, units):
    return client.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": event.id, "ticket_ids": [u.id for u in units]})


def test_purchase_replay_cancel_and_account_isolation(client, headers, db, stock):
    event, _, _, units = stock
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["booking_state"] == "bookable"
    held = acquire(client, headers, event, units[:2])
    assert held.status_code == 201, held.text
    ids = [h["id"] for h in held.json()["holds"]]
    other = auth(factories.user(db, "other-booking@example.com"))
    assert client.get("/api/booking/holds", params=[("hold_ids", ids[0])], headers=other).status_code == 404
    key = headers | {"Idempotency-Key": "one"}
    body = {"hold_ids": ids}
    result = client.post("/api/booking/orders", headers=key, json=body)
    assert result.status_code == 201, result.text
    order = result.json()
    assert order["status"] == "completed" and order["total_amount"] == "25.00"
    assert client.post("/api/booking/orders", headers=key, json=body).json() == order
    assert client.post("/api/booking/orders", headers=key, json={"hold_ids": ids[:1]}).status_code == 409
    assert client.get(f"/api/booking/orders/{order['id']}", headers=other).status_code == 404
    assert len(client.get("/api/booking/tickets", headers=headers).json()["items"]) == 2
    assert client.post(f"/api/booking/orders/{order['id']}/cancel", headers=headers).json()["status"] == "cancelled"
    assert client.post(f"/api/booking/orders/{order['id']}/cancel", headers=headers).status_code == 200
    assert client.post("/api/booking/orders", headers=key, json=body).json()["status"] == "cancelled"


def test_failure_expiry_and_ga(client, headers, db, stock, monkeypatch):
    event, _, ga, units = stock
    hold = acquire(client, headers, event, units[:1]).json()["holds"][0]
    monkeypatch.setattr(booking, "simulate_payment", lambda: False)
    body = {"hold_ids": [hold["id"]]}
    key = headers | {"Idempotency-Key": "failure"}
    result = client.post("/api/booking/orders", headers=key, json=body)
    assert result.status_code == 201 and result.json()["status"] == "failed"
    monkeypatch.setattr(booking, "simulate_payment", lambda: True)
    assert client.post("/api/booking/orders", headers=key, json=body).json()["status"] == "failed"
    replacement = acquire(client, headers, event, units[:1]).json()["holds"][0]
    from backend.models import ReserveSeat
    row = db.get(ReserveSeat, replacement["id"])
    row.created_at = datetime.now(UTC) - timedelta(minutes=10)
    row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    db.flush()
    assert acquire(client, headers, event, units[:1]).status_code == 201
    ga_body = {"kind": "ga", "event_id": event.id, "section_id": ga.id, "quantity": 2}
    assert client.post("/api/booking/holds", headers=headers, json=ga_body).status_code == 201
    assert client.post("/api/booking/holds", headers=headers, json=ga_body).status_code == 409


def test_expired_replacement_conflict_does_not_mutate_hold(client, headers, db, stock):
    from backend.models import ReserveSeat

    event, _, _, units = stock
    hold = acquire(client, headers, event, units[:1]).json()["holds"][0]
    row = db.get(ReserveSeat, hold["id"])
    row.created_at = datetime.now(UTC) - timedelta(minutes=10)
    row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    units[1].status = "cancelled"
    db.flush()
    assert acquire(client, headers, event, units[:2]).status_code == 409
    assert row.status == "active"
    assert acquire(client, headers, event, units[:1]).status_code == 201
    assert row.status == "expired"


def test_price_change_and_cancelled_history_do_not_consume_quota(client, headers, db, stock):
    event, _, _, units = stock
    event.max_tickets_per_user = 1
    db.flush()
    first = acquire(client, headers, event, units[:1]).json()["holds"][0]
    body = {"hold_ids": [first["id"]]}
    key = headers | {"Idempotency-Key": "price"}
    units[0].price = Decimal("13.00")
    db.flush()
    changed = client.post("/api/booking/orders", headers=key, json=body)
    assert changed.status_code == 409 and changed.json()["detail"]["code"] == "offer_changed"
    units[0].price = Decimal("12.50")
    db.flush()
    order = client.post("/api/booking/orders", headers=key, json=body).json()
    assert client.post(f"/api/booking/orders/{order['id']}/cancel", headers=headers).status_code == 200
    assert acquire(client, headers, event, units[1:2]).status_code == 201


def test_hold_read_release_and_validation(client, headers, db, stock):
    from backend.models import ReserveSeat

    event, _, _, units = stock
    ids = [h["id"] for h in acquire(client, headers, event, units[:2]).json()["holds"]]
    stranger = auth(factories.user(db, "holds-other@example.com"))
    assert client.get("/api/booking/holds", headers=headers, params=[("hold_ids", ids[0]), ("hold_ids", ids[0])]).status_code == 422
    assert client.post("/api/booking/holds/release", headers=stranger, json={"hold_ids": ids}).status_code == 404
    row = db.get(ReserveSeat, ids[0])
    row.created_at = datetime.now(UTC) - timedelta(minutes=10)
    row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    db.flush()
    assert client.get("/api/booking/holds", headers=headers, params=[("hold_ids", ids[0])]).json()["holds"][0]["status"] == "expired"
    released = client.post("/api/booking/holds/release", headers=headers, json={"hold_ids": ids}).json()["holds"]
    assert [h["status"] for h in released] == ["expired", "cancelled"]
    assert client.post("/api/booking/holds/release", headers=headers, json={"hold_ids": ids}).status_code == 200
    assert client.post("/api/booking/holds", headers=headers, json={"kind": "resale", "resale_id": 1}).status_code == 404
    assert acquire(client, headers, event, [units[0]]).status_code == 201


def test_order_and_ticket_reads_cancel_restrictions(client, headers, db, stock):
    from backend.models import Resale, ReserveSeat

    event, _, _, units = stock
    ids = [h["id"] for h in acquire(client, headers, event, units[:1]).json()["holds"]]
    order = client.post("/api/booking/orders", headers=headers | {"Idempotency-Key": "owned"}, json={"hold_ids": ids}).json()
    stranger = auth(factories.user(db, "owned-other@example.com"))
    assert client.get("/api/booking/orders", headers=headers).json()["total"] == 1
    assert client.get("/api/booking/orders", headers=stranger).json()["total"] == 0
    assert client.get(f"/api/booking/tickets/{units[0].id}", headers=headers).status_code == 200
    assert client.get(f"/api/booking/tickets/{units[0].id}", headers=stranger).status_code == 404
    resale = Resale(seller_id=units[0].owner_id, ticket_id=units[0].id, price=20, status="active")
    db.add(resale); db.flush()
    url = f"/api/booking/orders/{order['id']}/cancel"
    assert client.post(url, headers=stranger).status_code == 404
    assert client.post(url, headers=headers).status_code == 409
    resale.status = "cancelled"; db.flush()
    units[0].owner_id = factories.user(db, "transferred@example.com").id; db.flush()
    assert client.post(url, headers=headers).status_code == 409
    units[0].owner_id = db.get(ReserveSeat, ids[0]).user_id; db.flush()
    assert client.post(url, headers=headers).status_code == 200
    assert acquire(client, headers, event, units[:1]).status_code == 409


def test_unavailable_and_quota_cases(client, headers, db, stock):
    event, _, _, units = stock
    assert client.get("/api/booking/events/999999/inventory").status_code == 404
    event.max_tickets_per_user = 1; db.flush()
    assert acquire(client, headers, event, units[:2]).json()["detail"]["code"] == "limit_exceeded"
    assert client.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": event.id, "ticket_ids": [999999]}).status_code == 409
    event.booking_enabled = False; db.flush()
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["booking_state"] == "unconfigured"
    assert acquire(client, headers, event, units[:1]).json()["detail"]["code"] == "not_configured"
    event.booking_enabled = True; db.flush()
    units[0].status = "cancelled"; units[1].status = "cancelled"; units[2].status = "cancelled"; units[3].status = "cancelled"; db.flush()
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["reason"] == "inventory_empty"


def test_confirmation_rechecks_stock_limit_and_total(client, headers, db, stock):
    event, _, _, units = stock
    ids = [h["id"] for h in acquire(client, headers, event, units[:2]).json()["holds"]]
    body = {"hold_ids": ids}
    key = headers | {"Idempotency-Key": "checks"}
    units[0].status = "cancelled"; db.flush()
    assert client.post("/api/booking/orders", headers=key, json=body).json()["detail"]["code"] == "selection_unavailable"
    units[0].status = "available"; event.max_tickets_per_user = 1; db.flush()
    assert client.post("/api/booking/orders", headers=key, json=body).json()["detail"]["code"] == "limit_exceeded"
    from backend.models import ReserveSeat
    event.max_tickets_per_user = 4
    for unit, hold_id in zip(units, ids, strict=False):
        unit.price = Decimal("99999999.99")
        db.get(ReserveSeat, hold_id).quoted_price = unit.price
    db.flush()
    assert client.post("/api/booking/orders", headers=key, json=body).json()["detail"]["code"] == "selection_unavailable"


def test_started_event_rejects_booking_and_cancellation(client, headers, stock, monkeypatch):
    event, _, _, units = stock
    ids = [h["id"] for h in acquire(client, headers, event, units[:1]).json()["holds"]]
    order = client.post("/api/booking/orders", headers=headers | {"Idempotency-Key": "start"}, json={"hold_ids": ids}).json()
    monkeypatch.setattr(booking, "now", lambda: event.starts_at + timedelta(seconds=1))
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["reason"] == "event_started"
    assert client.post(f"/api/booking/orders/{order['id']}/cancel", headers=headers).status_code == 409
    assert acquire(client, headers, event, units[1:2]).status_code == 409


def test_unknown_event_and_mixed_event_holds(client, headers, db, stock, now):
    from backend.models import EventSection

    event, assigned, _, units = stock
    assert client.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": 999999, "ticket_ids": [units[0].id]}).status_code == 404
    other = factories.event(db, "Another", event.venue, now + timedelta(days=4))
    other.event_type, other.max_tickets_per_user, other.resale_enabled, other.timezone = "concert", 2, False, "America/New_York"
    db.add(EventSection(event_id=other.id, section_id=assigned.id, venue_id=event.venue_id, price=10)); db.flush()
    ticket = Ticket(event_id=other.id, section_id=assigned.id, seat_id=units[0].seat_id, price=10)
    db.add(ticket); db.flush(); other.booking_enabled = True; db.flush()
    first = acquire(client, headers, event, units[:1]).json()["holds"][0]["id"]
    second = acquire(client, headers, other, [ticket]).json()["holds"][0]["id"]
    response = client.post("/api/booking/orders", headers=headers | {"Idempotency-Key": "mixed"}, json={"hold_ids": [first, second]})
    assert response.status_code == 409
    assert all(h["status"] == "active" for h in client.get("/api/booking/holds", headers=headers, params=[("hold_ids", first), ("hold_ids", second)]).json()["holds"])


def test_movie_screening_link_revalidated(client, db, stock, catalog):
    event, _, _, _ = stock
    show = catalog["near_late"]
    event.booking_enabled = False
    show.event_id = event.id
    show.theater.venue_id = event.venue_id
    show.starts_at = event.starts_at
    db.flush()
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["booking_state"] == "unconfigured"
    event.event_type = "movie"
    event.booking_enabled = True
    db.flush()
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["booking_state"] == "bookable"
    show.starts_at += timedelta(hours=1)
    db.flush()
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["booking_state"] == "unconfigured"


def test_ga_selection_skips_active_holds(client, headers, db, stock):
    event, _, ga, _ = stock
    other = auth(factories.user(db, "ga-other@example.com"))
    body = {"kind": "ga", "event_id": event.id, "section_id": ga.id, "quantity": 1}
    first = client.post("/api/booking/holds", headers=headers, json=body)
    second = client.post("/api/booking/holds", headers=other, json=body)
    assert first.status_code == second.status_code == 201
    assert first.json()["holds"][0]["ticket_id"] != second.json()["holds"][0]["ticket_id"]


def test_ticket_history_survives_event_unconfiguration(client, headers, db, stock):
    event, _, _, units = stock
    ids = [h["id"] for h in acquire(client, headers, event, units[:1]).json()["holds"]]
    assert client.post("/api/booking/orders", headers=headers | {"Idempotency-Key": "history"}, json={"hold_ids": ids}).status_code == 201
    event.booking_enabled = False
    event.timezone = None
    event.resale_enabled = None
    db.flush()
    detail = client.get(f"/api/booking/tickets/{units[0].id}", headers=headers)
    listing = client.get("/api/booking/tickets", headers=headers)
    assert detail.status_code == listing.status_code == 200
    assert detail.json()["timezone"] == "UTC" and detail.json()["resale_enabled"] is False
    assert listing.json()["items"][0] == detail.json()
    event.timezone = "not/a-zone"
    db.flush()
    assert client.get(f"/api/booking/tickets/{units[0].id}", headers=headers).json()["timezone"] == "UTC"


def test_invalid_event_timezone_is_not_bookable(client, headers, db, stock):
    event, _, _, units = stock
    event.timezone = "not/a-zone"
    db.flush()
    assert client.get(f"/api/booking/events/{event.id}/inventory").json()["booking_state"] == "unconfigured"
    assert acquire(client, headers, event, units[:1]).json()["detail"]["code"] == "not_configured"


def test_catalog_keeps_local_ticket_prices_separate_from_provider_observations(client, db, stock):
    event_id = stock[0].id
    row = next(e for e in client.get("/api/events", params={"sort": "price"}).json()["items"] if e["id"] == event_id)
    assert row["booking_enabled"] and row["booking_price"] == 12.5
    assert row["cheapest_price"] == 32.5
    affordable = client.get("/api/events", params={"max_price": 13, "sort": "price"}).json()
    assert affordable["total"] == 1 and affordable["items"][0]["id"] == event_id
    db.execute(delete(TicketListing).where(TicketListing.event_id == event_id))
    db.flush()
    local_only = client.get("/api/events", params={"max_price": 13, "sort": "price"}).json()
    assert local_only["total"] == 1 and local_only["items"][0]["id"] == event_id
    assert local_only["items"][0]["cheapest_price"] is None
    for ticket in stock[3]:
        ticket.status = "cancelled"
    db.flush()
    row = next(e for e in client.get("/api/events").json()["items"] if e["id"] == event_id)
    assert row["booking_price"] is None and row["cheapest_price"] is None
