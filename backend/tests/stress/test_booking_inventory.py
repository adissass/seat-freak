from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.tests.stress.test_concurrency import hammer


def inventory(committed):
    with committed() as db:
        venue = db.scalar(text("INSERT INTO venues (name, city, capacity) VALUES ('Local', 'Demo', 1) RETURNING id"))
        event = db.scalar(text("INSERT INTO events (name, venue_id, starts_at) VALUES ('Show', :v, :start) RETURNING id"),
                          {"v": venue, "start": datetime.now(UTC) + timedelta(days=2)})
        section = db.scalar(text("INSERT INTO sections (venue_id, name, section_type, capacity) "
                                 "VALUES (:v, 'GA', 'ga', 1) RETURNING id"), {"v": venue})
        db.execute(text("INSERT INTO event_sections (event_id, section_id, venue_id, price) VALUES (:e, :s, :v, 10)"),
                   {"e": event, "s": section, "v": venue})
        user = db.scalar(text("INSERT INTO users (email, password_hash, display_name) VALUES ('stock@example.com','x','Fan') RETURNING id"))
        db.commit()
        return {"event": event, "section": section, "user": user}


def test_concurrent_ga_generation_cannot_exceed_section_capacity(committed):
    ids = inventory(committed)

    def insert(_):
        try:
            with committed() as db:
                db.execute(text("INSERT INTO tickets (event_id, section_id, price) VALUES (:event, :section, 10)"), ids)
                db.commit()
            return "created"
        except IntegrityError as exc:
            assert exc.orig.sqlstate == "23514"
            return "full"
    assert hammer(insert, n=8) == Counter(created=1, full=7)


def test_concurrent_active_holds_leave_one_reservation(committed):
    ids = inventory(committed)
    with committed() as db:
        ids["ticket"] = db.scalar(text("INSERT INTO tickets (event_id, section_id, price) "
                                      "VALUES (:event, :section, 10) RETURNING id"), ids)
        db.commit()

    def insert(_):
        try:
            with committed() as db:
                db.execute(text("INSERT INTO reserve_seat (user_id, ticket_id, quoted_price, expires_at) "
                                "VALUES (:user, :ticket, 10, now() + interval '5 minutes')"), ids)
                db.commit()
            return "held"
        except IntegrityError as exc:
            assert exc.orig.sqlstate == "23505"
            return "conflict"
    assert hammer(insert, n=8) == Counter(held=1, conflict=7)
