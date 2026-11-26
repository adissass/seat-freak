from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from backend.models import BookingOrder, Event, EventSection, ReserveSeat, Seat, Section, Ticket
from backend.services.tokens import create_access_token
from backend.tests import factories
from backend.tests.stress.test_concurrency import hammer


@pytest.fixture
def inventory(committed):
    with committed() as db:
        users = [factories.user(db, f"racer-{n}@example.com") for n in range(4)]
        venue = factories.venue(db, "Race venue", "Blacksburg", "24061", None, None)
        venue.address, venue.capacity = "1 Main", 4
        event = factories.event(db, "Race", venue, datetime.now(UTC) + timedelta(days=1))
        event.event_type, event.max_tickets_per_user, event.resale_enabled, event.timezone = "concert", 2, False, "America/New_York"
        db.flush()
        section = Section(venue_id=venue.id, name="Seats", section_type="assigned", capacity=4)
        db.add(section); db.flush()
        db.add(EventSection(event_id=event.id, section_id=section.id, venue_id=venue.id, price=10)); db.flush()
        seats = [Seat(section_id=section.id, row_number="A", seat_number=str(n)) for n in range(4)]
        db.add_all(seats); db.flush()
        tickets = [Ticket(event_id=event.id, section_id=section.id, seat_id=seat.id, price=10) for seat in seats]
        db.add_all(tickets); db.flush()
        event.booking_enabled = True
        db.commit()
        return {"event": event.id, "tickets": [t.id for t in tickets], "headers": [
            {"Authorization": f"Bearer {create_access_token(u.id)}"} for u in users]}


def test_overlapping_selections_are_atomic(live, inventory):
    ids, headers, event = inventory["tickets"], inventory["headers"], inventory["event"]
    def submit(i):
        body = {"kind": "assigned", "event_id": event, "ticket_ids": ids[i:i + 2]}
        return live.http.post("/api/booking/holds", headers=headers[i], json=body).status_code
    assert hammer(submit, 2) == Counter({201: 1, 409: 1})
    with live.factory() as db:
        assert db.scalar(select(func.count()).select_from(ReserveSeat)) == 2


def test_same_key_concurrent_confirmation_replays(live, inventory):
    ids, headers, event = inventory["tickets"], inventory["headers"][0], inventory["event"]
    held = live.http.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": event, "ticket_ids": ids[:2]}).json()
    body = {"hold_ids": [h["id"] for h in held["holds"]]}
    def submit(_):
        return live.http.post("/api/booking/orders", headers=headers | {"Idempotency-Key": "race"}, json=body).status_code
    assert hammer(submit, 4) == Counter({201: 1, 200: 3})
    with live.factory() as db:
        assert db.scalar(select(func.count()).select_from(BookingOrder)) == 1
        assert db.scalar(select(func.count()).select_from(Ticket).where(Ticket.status == "sold")) == 2


def test_event_update_is_seen_after_lock_wait(live, inventory):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import update

    from backend.models import Event

    event, ids, headers = inventory["event"], inventory["tickets"], inventory["headers"][0]
    started = threading.Event()
    body = {"kind": "assigned", "event_id": event, "ticket_ids": ids[:1]}
    with live.factory() as db, ThreadPoolExecutor(1) as pool:
        db.execute(update(Event).where(Event.id == event).values(status="cancelled"))
        def submit():
            started.set()
            return live.http.post("/api/booking/holds", headers=headers, json=body)
        future = pool.submit(submit)
        assert started.wait(2)
        db.commit()
        response = future.result(timeout=10)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "event_unavailable"
    with live.factory() as db:
        assert db.scalar(select(func.count()).select_from(ReserveSeat)) == 0


def test_confirmation_checks_expiry_after_event_lock_wait(live, inventory, monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import text, update

    from backend.models import Event
    from backend.services import booking

    event, ids, headers = inventory["event"], inventory["tickets"], inventory["headers"][0]
    response = live.http.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": event, "ticket_ids": ids[:1]})
    hold = response.json()["holds"][0]
    clock = [datetime.now(UTC)]
    monkeypatch.setattr(booking, "now", lambda: clock[0])
    waiting = text("select exists(select 1 from pg_stat_activity where wait_event_type = 'Lock' "
                   "and backend_type = 'client backend' and datname = current_database())")
    # Close blocking sessions before joining the worker, including on assertion failure.
    with ThreadPoolExecutor(1) as pool, live.factory() as blocker, live.factory() as observer:
        blocker.execute(update(Event).where(Event.id == event).values(status="scheduled"))
        assert not observer.scalar(waiting)
        future = pool.submit(live.http.post, "/api/booking/orders", headers=headers | {"Idempotency-Key": "expiry-wait"},
                             json={"hold_ids": [hold["id"]]})
        deadline = time.monotonic() + 10
        while True:
            observer.execute(text("select pg_stat_clear_snapshot()"))
            if observer.scalar(waiting):
                break
            assert time.monotonic() < deadline
            time.sleep(0.01)
        clock[0] = datetime.fromisoformat(hold["expires_at"]) + timedelta(seconds=1)
        blocker.commit()
        result = future.result(timeout=10)
    assert result.status_code == 409 and result.json()["detail"]["code"] == "hold_expired"
    with live.factory() as db:
        assert db.scalar(select(func.count()).select_from(BookingOrder)) == 0


def test_same_user_quota_race(live, inventory):
    ids, headers, event = inventory["tickets"], inventory["headers"][0], inventory["event"]
    def submit(i):
        return live.http.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": event, "ticket_ids": ids[i * 2:i * 2 + 2]}).status_code
    assert hammer(submit, 2) == Counter({201: 1, 409: 1})
    with live.factory() as db:
        assert db.scalar(select(func.count()).select_from(ReserveSeat)) == 2


def test_last_ga_unit_has_one_winner(live, inventory):
    from backend.models import Venue

    with live.factory() as db:
        event = db.get(Event, inventory["event"])
        venue = db.get(Venue, event.venue_id)
        venue.capacity = 5; db.flush()
        section = Section(venue_id=venue.id, name="Floor", section_type="ga", capacity=1)
        db.add(section); db.flush()
        db.add(EventSection(event_id=event.id, section_id=section.id, venue_id=venue.id, price=10)); db.flush()
        db.add(Ticket(event_id=event.id, section_id=section.id, price=10)); db.commit()
        section_id = section.id
    body = {"kind": "ga", "event_id": inventory["event"], "section_id": section_id, "quantity": 1}
    def submit(i):
        return live.http.post("/api/booking/holds", headers=inventory["headers"][i], json=body).status_code
    assert hammer(submit, 2) == Counter({201: 1, 409: 1})


def test_different_keys_cannot_confirm_same_hold_twice(live, inventory):
    ids, headers, event = inventory["tickets"], inventory["headers"][0], inventory["event"]
    held = live.http.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": event, "ticket_ids": ids[:1]}).json()
    body = {"hold_ids": [held["holds"][0]["id"]]}
    def submit(i):
        return live.http.post("/api/booking/orders", headers=headers | {"Idempotency-Key": f"different-{i}"}, json=body).status_code
    assert hammer(submit, 2) == Counter({201: 1, 409: 1})
    with live.factory() as db:
        assert db.scalar(select(func.count()).select_from(BookingOrder)) == 1


def resale_setup(live, inventory, count=1):
    with live.factory() as db:
        db.get(Event, inventory["event"]).resale_enabled = True
        db.commit()
    offers = []
    for i in range(count):
        headers = inventory["headers"][i]
        held = live.http.post("/api/booking/holds", headers=headers, json={"kind": "assigned", "event_id": inventory["event"], "ticket_ids": [inventory["tickets"][i]]}).json()
        result = live.http.post("/api/booking/orders", headers=headers | {"Idempotency-Key": f"primary-{i}"}, json={"hold_ids": [held["holds"][0]["id"]]})
        assert result.status_code == 201
        offer = live.http.post("/api/booking/resales", headers=headers, json={"ticket_id": inventory["tickets"][i], "price": 20 + i})
        assert offer.status_code == 201
        offers.append(offer.json())
    return offers


def test_resale_buyers_have_one_winner(live, inventory):
    offer = resale_setup(live, inventory)[0]
    def submit(i):
        return live.http.post("/api/booking/holds", headers=inventory["headers"][i + 1], json={"kind": "resale", "resale_id": offer["id"]}).status_code
    assert hammer(submit, 3) == Counter({201: 1, 409: 2})
    with live.factory() as db:
        assert db.scalar(select(func.count()).select_from(ReserveSeat).where(ReserveSeat.status == "active")) == 1


def test_opposite_resale_transfers_use_consistent_user_lock_order(live, inventory):
    offers = resale_setup(live, inventory, 2)
    holds = [live.http.post("/api/booking/holds", headers=inventory["headers"][i], json={"kind": "resale", "resale_id": offers[1-i]["id"]}).json()["holds"][0] for i in range(2)]
    def submit(i):
        return live.http.post("/api/booking/orders", headers=inventory["headers"][i] | {"Idempotency-Key": "swap"}, json={"hold_ids": [holds[i]["id"]]}).status_code
    assert hammer(submit, 2) == Counter({201: 2})
    with live.factory() as db:
        from backend.models import Resale
        assert db.scalar(select(func.count()).select_from(Resale).where(Resale.status == "sold")) == 2
        assert db.scalar(select(func.count()).select_from(BookingOrder)) == 4
        assert db.get(Ticket, inventory["tickets"][0]).owner_id != offers[0]["seller_id"]
        assert db.get(Ticket, inventory["tickets"][1]).owner_id != offers[1]["seller_id"]


def test_concurrent_admin_publication_never_duplicates_assigned_or_ga(live, committed):
    from backend.tests.api.conftest import auth

    with committed() as db:
        admin = factories.user(db, "publish-admin@example.com", is_admin=True)
        venue = factories.venue(db, "Publish race", "Blacksburg", "24061", None, None)
        venue.address, venue.capacity = "1 Main", 4
        event = factories.event(db, "Publish race", venue, datetime.now(UTC) + timedelta(days=3))
        event.event_type, event.max_tickets_per_user, event.resale_enabled, event.timezone = "concert", 4, True, "UTC"
        db.flush()
        sections = [Section(venue_id=venue.id, name=kind, section_type=kind, capacity=2) for kind in ("assigned", "ga")]
        db.add_all(sections); db.flush()
        for section in sections:
            db.add(EventSection(event_id=event.id, section_id=section.id, venue_id=venue.id, price=10))
        db.add_all([Seat(section_id=sections[0].id, row_number="A", seat_number=str(n)) for n in (1, 2)])
        db.commit()
        event_id, creds = event.id, auth(admin)
    def submit(_):
        return live.http.post(f"/api/admin/booking/events/{event_id}/publish", headers=creds).status_code
    assert hammer(submit, 4) == Counter({200: 4})
    with live.factory() as db:
        tickets = db.scalars(select(Ticket).where(Ticket.event_id == event_id)).all()
        assert len(tickets) == 4
        assert len({t.seat_id for t in tickets if t.seat_id is not None}) == 2
        assert sum(t.seat_id is None for t in tickets) == 2
