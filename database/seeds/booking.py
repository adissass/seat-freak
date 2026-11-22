"""Bounded, fictional local inventory and simulated booking history."""

import hashlib
import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import (
    BookingOrder,
    EventSection,
    Movie,
    OrderItem,
    Payment,
    Resale,
    ReserveSeat,
    Seat,
    Section,
    Showtime,
    Ticket,
    Venue,
)
from database.seeds.scenarios import TZ, _event


def seed_booking(session: Session, today: date, now: datetime, *, users, categories, venues, theaters) -> dict[str, int]:
    lyric = theaters["lyric"]
    movie_venue = Venue(name=lyric.name, address=lyric.address, city=lyric.city, state=lyric.state,
                        postal_code=lyric.postal_code, country="US", capacity=8)
    session.add(movie_venue)
    session.flush()
    lyric.venue_id = movie_venue.id
    session.flush()

    specs = [
        ("booking-assigned", "Demo: Assigned Seats", venues["moss-arts-center"], "Rock", "concert", "assigned", 8, "40.00"),
        ("booking-ga", "Demo: General Admission", venues["berglund-center"], "Basketball", "sports", "ga", 6, "25.00"),
        ("booking-movie", "Demo: Movie Screening", movie_venue, "Theatre", "movie", "assigned", 8, "9.00"),
    ]
    inventories = []
    for index, (key, name, venue, category, kind, mode, capacity, amount) in enumerate(specs):
        starts = datetime.combine(today + timedelta(days=3 + index), time(19), tzinfo=TZ)
        event = _event(session, key, name, venue, categories[category], starts)
        event.description = "Fictional local inventory and simulated payment; not valid admission."
        event.event_type, event.max_tickets_per_user, event.resale_enabled = kind, 4, True
        section = Section(venue_id=venue.id, name="Demo section", section_type=mode, capacity=capacity)
        session.add(section)
        session.flush()
        session.add(EventSection(event_id=event.id, section_id=section.id, venue_id=venue.id, price=Decimal(amount)))
        session.flush()
        seats = [Seat(section_id=section.id, row_number="A", seat_number=str(i + 1)) for i in range(capacity)] if mode == "assigned" else []
        session.add_all(seats)
        session.flush()
        tickets = [Ticket(event_id=event.id, section_id=section.id, seat_id=seats[i].id if seats else None,
                          price=Decimal(amount), status="available") for i in range(capacity)]
        session.add_all(tickets)
        session.flush()
        if kind == "movie":
            movie = session.scalar(select(Movie).where(Movie.tmdb_id.is_not(None)).order_by(Movie.id).limit(1))
            session.add(Showtime(event_id=event.id, theater_id=lyric.id, movie_id=movie.id,
                                 starts_at=starts, format="standard", source_code="seed"))
            session.flush()
        event.booking_enabled = True
        session.flush()
        inventories.append(tickets)

    _event(session, "booking-unconfigured", "Demo: Booking Not Configured", venues["jefferson-center"],
           categories["Rock"], datetime.combine(today + timedelta(days=6), time(19), tzinfo=TZ))
    assigned, ga, movie = inventories
    demo, alex, jordan = users[0], users[2], users[3]

    def hold(ticket, user, status, created, expires):
        row = ReserveSeat(ticket_id=ticket.id, user_id=user.id, quoted_price=ticket.price,
                          status=status, created_at=created, expires_at=expires)
        session.add(row)
        session.flush()
        return row

    completed = hold(assigned[0], demo, "completed", now - timedelta(minutes=10), now - timedelta(minutes=5))
    failed = hold(ga[0], alex, "cancelled", now - timedelta(minutes=10), now - timedelta(minutes=5))
    hold(assigned[1], alex, "active", now, now + timedelta(minutes=5))
    hold(ga[1], jordan, "expired", now - timedelta(minutes=10), now - timedelta(minutes=5))
    hold(ga[2], jordan, "active", now - timedelta(minutes=10), now - timedelta(minutes=5))
    transferred = hold(assigned[2], alex, "completed", now - timedelta(minutes=20), now - timedelta(minutes=15))
    movie_hold = hold(movie[0], jordan, "completed", now - timedelta(minutes=10), now - timedelta(minutes=5))
    ga_hold = hold(ga[3], demo, "completed", now - timedelta(minutes=10), now - timedelta(minutes=5))

    def order(ticket, user, reservation, key, status, *, resale=None):
        fingerprint = hashlib.sha256(json.dumps({"hold_ids": [reservation.id], "payment_method": "simulated"},
                                                 sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        amount = resale.price if resale else ticket.price
        booking = BookingOrder(user_id=user.id, event_id=ticket.event_id, total_amount=amount, currency="USD",
                               status=status, idempotency_key=key, request_fingerprint=fingerprint,
                               created_at=reservation.created_at + timedelta(minutes=1))
        session.add(booking)
        session.flush()
        session.add(Payment(order_id=booking.id, amount=amount, payment_method="simulated",
                            status="succeeded" if status == "completed" else "failed"))
        session.add(OrderItem(order_id=booking.id, event_id=ticket.event_id, ticket_id=ticket.id,
                              resale_id=resale.id if resale else None, price=amount))
        if status == "completed":
            ticket.status, ticket.owner_id = "sold", user.id
        session.flush()

    order(assigned[0], demo, completed, "seed-assigned", "completed")
    order(ga[0], alex, failed, "seed-failed", "failed")
    order(assigned[2], alex, transferred, "seed-original", "completed")
    order(movie[0], jordan, movie_hold, "seed-movie", "completed")
    order(ga[3], demo, ga_hold, "seed-ga", "completed")
    active = Resale(ticket_id=assigned[0].id, seller_id=demo.id, price=Decimal("45.00"), status="active")
    sold = Resale(ticket_id=assigned[2].id, seller_id=alex.id, price=Decimal("42.00"), status="sold",
                  created_at=now - timedelta(minutes=12))
    session.add_all([active, sold])
    session.flush()
    resale_hold = ReserveSeat(ticket_id=assigned[2].id, user_id=jordan.id, resale_id=sold.id,
                              quoted_price=sold.price, status="completed", created_at=now - timedelta(minutes=10),
                              expires_at=now - timedelta(minutes=5))
    session.add(resale_hold)
    session.flush()
    order(assigned[2], jordan, resale_hold, "seed-resale", "completed", resale=sold)
    return {"booking_events": 4, "booking_showtimes": 1, "booking_venues": 1}
