from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from backend.booking_contract import OPERATIONS
from backend.models import BookingOrder, Event, EventSection, EventSource, OrderItem, Section, Ticket
from backend.services import booking, booking_admin
from backend.sync.events import upsert_event
from backend.tests import factories
from backend.tests.api import test_booking
from backend.tests.api.conftest import auth
from backend.tests.test_sync import tm_event

stock = test_booking.stock
BASE = "/api/admin/booking"


def call(client, admin, method, path, body=None, status=200):
    response = client.request(method, BASE + path, headers=auth(admin), **({"json": body} if body is not None else {}))
    assert response.status_code == status, response.text
    return response.json()


def draft(client, admin, now, capacity=4, section_type="assigned"):
    venue = call(client, admin, "POST", "/venues", dict(name="Admin hall", address="1 Main", city="Blacksburg", capacity=capacity), 201)
    section = call(client, admin, "POST", f"/venues/{venue['id']}/sections", dict(name="Main", section_type=section_type, capacity=capacity), 201)
    body = dict(name="Admin concert", venue_id=venue["id"], starts_at=(now+timedelta(days=4)).isoformat(), timezone="America/New_York", event_type="concert", max_tickets_per_user=4, resale_enabled=True)
    event = call(client, admin, "POST", "/events", body, 201)
    return venue, section, event, body


@pytest.mark.parametrize("method,path,body,response,status,access", OPERATIONS)
def test_every_admin_route_enforces_authorization(client, headers, method, path, body, response, status, access):
    if access != "admin":
        return
    import re
    path = re.sub(r"{\w+}", "1", path)
    for creds, expected in (({}, 401), (headers, 403)):
        assert client.request(method, "/api"+path, headers=creds, json={}).status_code == expected


def test_draft_layout_edits_publication_and_immutable_history(client, admin, headers, now, db):
    venue, section, event, body = draft(client, admin, now, 2)
    vid, sid, eid = venue["id"], section["id"], event["id"]
    venue_body = {k:v for k,v in venue.items() if k!="id"}
    assert call(client,admin,"PATCH",f"/venues/{vid}",venue_body|{"name":"Edited hall"})["name"] == "Edited hall"
    section_body = dict(name="Balcony", section_type="assigned", capacity=2)
    assert call(client,admin,"PATCH",f"/sections/{sid}",section_body)["name"] == "Balcony"
    seat = call(client,admin,"POST",f"/sections/{sid}/seats",dict(row_number="A",seat_number="1"),201)
    assert call(client,admin,"PATCH",f"/seats/{seat['id']}",dict(row_number="B",seat_number="1"))["row_number"] == "B"
    assert call(client,admin,"PATCH",f"/events/{eid}",body|{"name":"Edited concert"})["name"] == "Edited concert"
    for price in ("10.00","12.50"):
        assert call(client,admin,"PUT",f"/events/{eid}/sections",dict(section_id=sid,price=price))["price"] == price
    call(client,admin,"POST",f"/events/{eid}/publish",status=409)
    assert db.scalar(select(func.count()).select_from(Ticket)) == 0
    call(client,admin,"POST",f"/sections/{sid}/seats",dict(row_number="B",seat_number="2"),201)
    published = call(client,admin,"POST",f"/events/{eid}/publish")
    assert published["booking_enabled"] is True
    assert call(client,admin,"POST",f"/events/{eid}/publish") == published
    assert db.scalar(select(func.count()).select_from(Ticket)) == 2
    units = db.scalars(select(Ticket).where(Ticket.event_id==eid).order_by(Ticket.id)).all()
    held = test_booking.acquire(client,headers,db.get(Event,eid),units[:1]).json()["holds"]
    mutations = [("PATCH",f"/venues/{vid}",venue_body),("PATCH",f"/sections/{sid}",section_body),
        ("PATCH",f"/seats/{seat['id']}",dict(row_number="Z",seat_number="1")),
        ("POST",f"/sections/{sid}/seats",dict(row_number="Z",seat_number="3")),
        ("PATCH",f"/events/{eid}",body),("PUT",f"/events/{eid}/sections",dict(section_id=sid,price="99.00"))]
    for method,path,payload in mutations:
        call(client,admin,method,path,payload,409)
    order = client.post("/api/booking/orders",headers=headers|{"Idempotency-Key":"admin-safe"},json={"hold_ids":[h["id"] for h in held]}).json()
    assert order["status"] == "completed" and order["total_amount"] == "12.50"
    assert client.post(f"/api/booking/orders/{order['id']}/cancel",headers=headers).status_code==200
    call(client,admin,"PATCH",f"/events/{eid}",body,status=409)
    assert db.get(Ticket,units[0].id).status=="cancelled"
    assert call(client,admin,"GET","/venues")["total"]==1
    assert call(client,admin,"GET",f"/venues/{vid}/sections")["items"][0]["id"]==sid
    assert call(client,admin,"GET",f"/sections/{sid}/seats")["total"]==2
    assert call(client,admin,"GET","/events")["total"]==1
    assert call(client,admin,"GET",f"/events/{eid}")["name"]=="Edited concert"
    assert call(client,admin,"GET",f"/events/{eid}/sections")["items"]==[dict(section_id=sid,price="12.50")]


def test_capacity_modes_duplicates_bad_ids_and_incomplete_events(client,admin,now,db):
    venue,section,event,body = draft(client,admin,now,2)
    vid,sid,eid=venue["id"],section["id"],event["id"]
    for payload in (dict(name="Overflow",section_type="ga",capacity=1),dict(name="Main",section_type="assigned",capacity=1)):
        call(client,admin,"POST",f"/venues/{vid}/sections",payload,409)
    seat_body=dict(row_number="A",seat_number="1")
    call(client,admin,"POST",f"/sections/{sid}/seats",seat_body,201)
    call(client,admin,"POST",f"/sections/{sid}/seats",seat_body,409)
    call(client,admin,"PATCH",f"/sections/{sid}",dict(name="Main",section_type="ga",capacity=2),409)
    call(client,admin,"PATCH",f"/venues/{vid}",dict(name="Small",address="Main",city="City",capacity=1),409)
    call(client,admin,"POST",f"/events/{eid}/publish",status=409)
    call(client,admin,"PATCH",f"/events/{eid}",body|{"starts_at":(now-timedelta(days=1)).isoformat()})
    call(client,admin,"POST",f"/events/{eid}/publish",status=409)
    for path in ("/events/999999","/venues/999999/sections","/sections/999999/seats","/events/999999/sections"):
        call(client,admin,"GET",path,status=404)
    call(client,admin,"POST","/venues",dict(name=" ",address="A",city="B",capacity=0),422)
    call(client,admin,"PATCH",f"/events/{eid}",body|{"timezone":"invalid"},422)
    call(client,admin,"PATCH",f"/events/{eid}",body|{"starts_at":"2027-01-01T00:00:00"},422)
    assert call(client,admin,"GET","/venues?limit=1&offset=1")["items"]==[]


def test_ga_bound_cross_venue_and_partial_inventory_retry(client,admin,now,db):
    venue,section,event,body=draft(client,admin,now,1001,"ga")
    sid,eid=section["id"],event["id"]
    other=factories.venue(db,"Other","Blacksburg","24061",None,None)
    other.address,other.capacity="2 Main",3;db.flush()
    foreign=Section(venue_id=other.id,name="Foreign",section_type="ga",capacity=3)
    db.add(foreign);db.flush()
    call(client,admin,"PUT",f"/events/{eid}/sections",dict(section_id=foreign.id,price="1.00"),409)
    call(client,admin,"PUT",f"/events/{eid}/sections",dict(section_id=sid,price="5.00"))
    call(client,admin,"PATCH",f"/events/{eid}",body|{"venue_id":other.id},409)
    call(client,admin,"POST",f"/events/{eid}/publish",status=409)
    call(client,admin,"PATCH",f"/sections/{sid}",dict(name="Main",section_type="ga",capacity=2))
    call(client,admin,"POST",f"/sections/{sid}/seats",dict(row_number="A",seat_number="1"),409)
    # Recover pre-existing, bounded units without duplicating them (including cancelled units).
    unit=Ticket(event_id=eid,section_id=sid,price=6,status="cancelled")
    db.add(unit);db.flush()
    call(client,admin,"POST",f"/events/{eid}/publish",status=409)
    unit.price=5;db.flush()
    call(client,admin,"POST",f"/events/{eid}/publish")
    call(client,admin,"POST",f"/events/{eid}/publish")
    assert db.scalar(select(func.count()).select_from(Ticket).where(Ticket.event_id==eid))==2
    # A draft with no allocations may move to a compatible venue.
    fresh=call(client,admin,"POST","/events",body|{"name":"Move me"},201)
    assert call(client,admin,"PATCH",f"/events/{fresh['id']}",body|{"venue_id":other.id})["venue_id"]==other.id


def test_screening_links_and_publication(client,admin,catalog,now,db):
    venue,section,event,body=draft(client,admin,now,2,"ga")
    eid,vid,sid=event["id"],venue["id"],section["id"]
    show=catalog["near_late"]
    assert call(client,admin,"GET","/screenings")["total"]==3
    call(client,admin,"PUT",f"/theaters/{show.theater_id}/venue",dict(venue_id=vid))
    call(client,admin,"PUT",f"/theaters/{show.theater_id}/venue",dict(venue_id=vid))
    call(client,admin,"PUT",f"/theaters/{show.theater_id}/venue",dict(venue_id=catalog["moss"].id),409)
    call(client,admin,"PUT",f"/showtimes/{show.id}/event",dict(event_id=eid),409)
    call(client,admin,"PATCH",f"/events/{eid}",body|{"event_type":"movie","starts_at":show.starts_at.isoformat()})
    call(client,admin,"PUT",f"/events/{eid}/sections",dict(section_id=sid,price="10.00"))
    # Publishing a movie with no screening rolls back all newly generated stock.
    call(client,admin,"POST",f"/events/{eid}/publish",status=409)
    assert db.scalar(select(func.count()).select_from(Ticket))==0
    call(client,admin,"PUT",f"/showtimes/{show.id}/event",dict(event_id=eid))
    call(client,admin,"PUT",f"/showtimes/{show.id}/event",dict(event_id=eid))
    call(client,admin,"POST",f"/events/{eid}/publish")
    call(client,admin,"PUT",f"/showtimes/{show.id}/event",dict(event_id=eid),409)
    assert client.get(f"/api/booking/events/{eid}/inventory").json()["booking_state"]=="bookable"


def test_reports_use_recorded_primary_and_resale_totals_and_creation_boundaries(client,admin,headers,stock,db,now,monkeypatch,user):
    event,_,_,units=stock
    def buy(unit,key,creds=headers):
        holds=test_booking.acquire(client,creds,event,[unit]).json()["holds"]
        return client.post("/api/booking/orders",headers=creds|{"Idempotency-Key":key},json={"hold_ids":[h["id"] for h in holds]}).json()
    primary=buy(units[0],"primary")
    seller=client.post("/api/booking/resales",headers=headers,json=dict(ticket_id=units[0].id,price="30.00")).json()
    buyer=auth(factories.user(db,"report-buyer@example.com"))
    holds=client.post("/api/booking/holds",headers=buyer,json=dict(kind="resale",resale_id=seller["id"])).json()["holds"]
    resale=client.post("/api/booking/orders",headers=buyer|{"Idempotency-Key":"resale"},json={"hold_ids":[h["id"] for h in holds]}).json()
    cancelled=buy(units[1],"cancelled")
    client.post(f"/api/booking/orders/{cancelled['id']}/cancel",headers=headers)
    monkeypatch.setattr(booking,"simulate_payment",lambda:False)
    failed=client.post("/api/booking/holds",headers=headers,json=dict(kind="ga",event_id=event.id,section_id=stock[2].id,quantity=1)).json()["holds"]
    failed=client.post("/api/booking/orders",headers=headers|{"Idempotency-Key":"fail"},json={"hold_ids":[h["id"] for h in failed]}).json()
    for row_id in (primary["id"],resale["id"],cancelled["id"],failed["id"]):
        db.get(BookingOrder,row_id).created_at=now
    # A historical pending record exactly at the exclusive end belongs to the next window.
    pending=BookingOrder(user_id=user.id,event_id=event.id,total_amount=7,status="pending",idempotency_key="pending",request_fingerprint="a"*64,created_at=now+timedelta(days=1))
    db.add(pending)
    units[0].price=Decimal("99.00");db.flush()
    start,end=now.isoformat(),(now+timedelta(days=1)).isoformat()
    url=f"/reports?start={start.replace('+','%2B')}&end={end.replace('+','%2B')}"
    report=call(client,admin,"GET",url)
    assert report["items"]==[dict(event_id=event.id,completed_primary_orders=1,completed_resale_orders=1,primary_amount="12.50",resale_amount="30.00",failed_orders=1,cancelled_orders=1,pending_orders=0,currency="USD")]
    assert call(client,admin,"GET",url+"&offset=1")["items"]==[]
    assert call(client,admin,"GET",f"/reports?start={end.replace('+','%2B')}&end={(now+timedelta(days=2)).isoformat().replace('+','%2B')}")["items"][0]["pending_orders"]==1
    call(client,admin,"GET",f"/reports?start={start.replace('+','%2B')}&end={start.replace('+','%2B')}",status=422)
    call(client,admin,"GET","/reports?start=2026-01-01T00:00:00&end=2027-01-01T00:00:00",status=422)
    assert db.scalar(select(func.count()).select_from(OrderItem))==4


def test_provider_refresh_preserves_issued_admission_but_records_observations(db,now):
    data=tm_event()
    event=upsert_event(db,data,now)
    event.event_type,event.max_tickets_per_user,event.resale_enabled="sports",4,True
    event.venue.address,event.venue.capacity="1 Main",2;db.flush()
    section=Section(venue_id=event.venue_id,name="Floor",section_type="ga",capacity=2)
    db.add(section);db.flush()
    db.add(EventSection(event_id=event.id,section_id=section.id,venue_id=event.venue_id,price=10));db.flush()
    db.add(Ticket(event_id=event.id,section_id=section.id,price=10));db.flush()
    # Even disabled issued inventory must not silently move under existing history.
    for enabled in (False,True):
        if enabled:
            event.timezone="America/New_York";db.flush()
            event.booking_enabled=True;db.flush()
        updated=upsert_event(db,replace(data,name="Moved",starts_at=data.starts_at+timedelta(days=1),timezone="UTC",status="cancelled",time_tba=True),now+timedelta(hours=1))
        assert updated.id==event.id and (updated.name,updated.starts_at,updated.status,updated.time_tba)==(data.name,data.starts_at,"scheduled",False)
        assert db.scalar(select(EventSource).where(EventSource.event_id==event.id)).status=="cancelled"


def test_event_lock_detects_venue_changes_before_update(db,catalog,monkeypatch):
    original=booking_admin.get
    event=catalog["concert"]
    calls=[]
    def change(db,model,row_id,lock=False):
        row=original(db,model,row_id,lock)
        if model is Event and lock:
            row.venue_id=catalog["berglund"].id
        calls.append(model)
        return row
    monkeypatch.setattr(booking_admin,"get",change)
    from fastapi import HTTPException

    from backend.schemas.booking import BookingEventIn
    with pytest.raises(HTTPException,match="409"):
        booking_admin.lock_event(db,event.id)
    event.venue_id=catalog["moss"].id;db.flush()
    with pytest.raises(HTTPException,match="409"):
        booking_admin.event(db,BookingEventIn(name="Draft",venue_id=event.venue_id,starts_at=event.starts_at,timezone="UTC",event_type="concert",max_tickets_per_user=4,resale_enabled=False),event.id)
