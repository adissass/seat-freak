from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from backend.models import Resale, ReserveSeat, Ticket
from backend.services import booking
from backend.tests import factories
from backend.tests.api import test_booking
from backend.tests.api.conftest import auth

stock = test_booking.stock
acquire = test_booking.acquire


@pytest.fixture
def market(client, headers, db, stock):
    event, _, _, units = stock
    hold = acquire(client, headers, event, units[:1]).json()["holds"][0]
    order = client.post("/api/booking/orders", headers=headers | {"Idempotency-Key": "original"}, json={"hold_ids": [hold["id"]]}).json()
    response = client.post("/api/booking/resales", headers=headers, json={"ticket_id": units[0].id, "price": "20.00"})
    assert response.status_code == 201, response.text
    buyer = factories.user(db, "resale-buyer@example.com")
    return event, units, order, response.json(), buyer, auth(buyer)


def hold_offer(client, headers, offer):
    return client.post("/api/booking/holds", headers=headers, json={"kind": "resale", "resale_id": offer["id"]})


def confirm(client, headers, hold, key="resale"):
    return client.post("/api/booking/orders", headers=headers | {"Idempotency-Key": key}, json={"hold_ids": [hold["id"]]})


def test_market_edit_transfer_history_and_replay(client, headers, db, market):
    event, units, original, offer, buyer, buyer_headers = market
    assert client.get("/api/booking/resales", params={"event_id": event.id}).json()["items"] == [offer]
    assert client.get("/api/booking/resales", params={"event_id": event.id + 100}).json()["total"] == 0
    assert client.get("/api/booking/resales", params={"offset": 1}).json()["items"] == []
    assert client.get(f"/api/booking/resales/{offer['id']}").json() == offer
    assert client.get("/api/booking/resales/mine", headers=buyer_headers).json()["total"] == 0
    assert client.patch(f"/api/booking/resales/{offer['id']}", headers=headers, json={"price": "22.50"}).status_code == 200
    held = hold_offer(client, buyer_headers, offer).json()["holds"][0]
    assert held["resale_id"] == offer["id"] and held["quoted_price"] == "22.50"
    assert client.get("/api/booking/resales").json()["total"] == 0
    assert client.get(f"/api/booking/resales/{offer['id']}").status_code == 404
    for method, path, body in [("patch", f"/api/booking/resales/{offer['id']}", {"price": 24}),
                               ("post", f"/api/booking/resales/{offer['id']}/cancel", None),
                               ("post", "/api/booking/resales", {"ticket_id": units[0].id, "price": 25})]:
        assert client.request(method, path, headers=headers, json=body).status_code == 409
    result = confirm(client, buyer_headers, held)
    assert result.status_code == 201, result.text
    order = result.json()
    assert order["status"] == "completed" and order["total_amount"] == "22.50"
    assert order["items"][0]["ticket_id"] == units[0].id and order["items"][0]["resale_id"] == offer["id"]
    assert confirm(client, buyer_headers, held).json() == order
    assert db.get(Ticket, units[0].id).owner_id == buyer.id
    assert client.get("/api/booking/tickets", headers=headers).json()["total"] == 0
    assert client.get(f"/api/booking/orders/{original['id']}", headers=headers).json()["total_amount"] == "12.50"
    assert client.post(f"/api/booking/orders/{original['id']}/cancel", headers=headers).status_code == 409
    assert client.post("/api/booking/resales", headers=headers, json={"ticket_id": units[0].id, "price": 25}).status_code == 404
    assert client.post(f"/api/booking/resales/{offer['id']}/cancel", headers=headers).status_code == 409
    assert client.get("/api/booking/resales/mine", headers=headers).json()["items"][0]["status"] == "sold"
    assert client.get(f"/api/booking/orders/{order['id']}", headers=headers).status_code == 404


def test_fail_expire_release_cancel_and_relist(client, headers, db, market, monkeypatch):
    _, units, _, offer, buyer, buyer_headers = market
    held = hold_offer(client, buyer_headers, offer).json()["holds"][0]
    monkeypatch.setattr(booking, "simulate_payment", lambda: False)
    failed = confirm(client, buyer_headers, held).json()
    assert failed["status"] == "failed" and failed["payment"]["status"] == "failed"
    assert db.get(Ticket, units[0].id).owner_id != buyer.id
    assert db.get(Resale, offer["id"]).status == "active"
    assert db.get(ReserveSeat, held["id"]).status == "cancelled"
    monkeypatch.setattr(booking, "simulate_payment", lambda: True)
    assert confirm(client, buyer_headers, held).json() == failed
    replacement = hold_offer(client, buyer_headers, offer).json()["holds"][0]
    row = db.get(ReserveSeat, replacement["id"])
    row.created_at = datetime.now(UTC) - timedelta(minutes=10)
    row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    db.flush()
    assert confirm(client, buyer_headers, replacement, "expired").json()["detail"]["code"] == "hold_expired"
    assert client.get("/api/booking/resales").json()["total"] == 1
    again = hold_offer(client, buyer_headers, offer).json()["holds"][0]
    assert row.status == "expired"
    assert client.post("/api/booking/holds/release", headers=buyer_headers, json={"hold_ids": [again["id"]]}).status_code == 200
    for _ in range(2):
        assert client.post(f"/api/booking/resales/{offer['id']}/cancel", headers=headers).json()["status"] == "cancelled"
    assert client.patch(f"/api/booking/resales/{offer['id']}", headers=headers, json={"price": 25}).status_code == 409
    assert client.post("/api/booking/resales", headers=headers, json={"ticket_id": units[0].id, "price": 25}).status_code == 201


def test_resale_permissions_and_validation(client, headers, db, market):
    event, units, _, offer, _, buyer_headers = market
    assert client.post("/api/booking/resales", json={"ticket_id": units[0].id, "price": 10}).status_code == 401
    for ticket_id in [units[0].id, 999999]:
        assert client.post("/api/booking/resales", headers=buyer_headers, json={"ticket_id": ticket_id, "price": 10}).status_code == 404
    for price in [0, -1, "NaN", "1.001"]:
        assert client.post("/api/booking/resales", headers=headers, json={"ticket_id": units[0].id, "price": price}).status_code == 422
    assert client.patch(f"/api/booking/resales/{offer['id']}", headers=buyer_headers, json={"price": 10}).status_code == 404
    assert client.post(f"/api/booking/resales/{offer['id']}/cancel", headers=buyer_headers).status_code == 404
    assert hold_offer(client, headers, offer).json()["detail"]["code"] == "invalid_transition"
    assert hold_offer(client, buyer_headers, {"id": 999999}).status_code == 404
    assert client.get("/api/booking/resales/999999").status_code == 404
    assert client.post("/api/booking/resales", headers=headers, json={"ticket_id": units[0].id, "price": 10}).status_code == 409
    event.resale_enabled = False; db.flush()
    assert client.post("/api/booking/resales", headers=headers, json={"ticket_id": units[0].id, "price": 10}).status_code == 409
    assert client.patch(f"/api/booking/resales/{offer['id']}", headers=headers, json={"price": 10}).status_code == 409
    assert hold_offer(client, buyer_headers, offer).json()["detail"]["code"] == "event_unavailable"
    assert client.get("/api/booking/resales").json()["total"] == 0


@pytest.mark.parametrize("change", ["offer", "owner", "status", "price"])
def test_stale_offer_rejected_at_confirmation(client, db, market, change):
    _, units, _, offer, buyer, buyer_headers = market
    held = hold_offer(client, buyer_headers, offer).json()["holds"][0]
    if change == "offer": db.get(Resale, offer["id"]).status = "cancelled"
    if change == "owner": units[0].owner_id = buyer.id
    if change == "status": units[0].status = "cancelled"
    if change == "price": db.get(Resale, offer["id"]).price = Decimal("21.00")
    db.flush()
    result = confirm(client, buyer_headers, held)
    assert result.status_code == 409
    assert result.json()["detail"]["code"] == ("offer_changed" if change == "price" else "selection_unavailable")


def test_buyer_quota_competition_and_mixed_holds(client, headers, db, market):
    event, units, _, offer, buyer, buyer_headers = market
    event.max_tickets_per_user = 1; db.flush()
    primary = acquire(client, buyer_headers, event, units[1:2]).json()["holds"][0]
    assert hold_offer(client, buyer_headers, offer).json()["detail"]["code"] == "limit_exceeded"
    event.max_tickets_per_user = 4; db.flush()
    held = hold_offer(client, buyer_headers, offer).json()["holds"][0]
    competitor = auth(factories.user(db, "resale-competitor@example.com"))
    assert hold_offer(client, competitor, offer).json()["detail"]["code"] == "selection_unavailable"
    mixed = client.post("/api/booking/orders", headers=buyer_headers | {"Idempotency-Key": "mixed"}, json={"hold_ids": [primary["id"], held["id"]]})
    assert mixed.status_code == 409 and mixed.json()["detail"]["message"] == "One resale ticket per order"


def test_cancelled_ticket_cannot_be_listed(client, headers, db, market):
    _, units, _, offer, _, _ = market
    db.get(Resale, offer["id"]).status = "cancelled"
    units[0].status = "cancelled"; db.flush()
    assert client.post("/api/booking/resales", headers=headers, json={"ticket_id": units[0].id, "price": 10}).status_code == 409
    assert client.patch(f"/api/booking/resales/{offer['id']}", headers=headers, json={"price": 10}).status_code == 409
