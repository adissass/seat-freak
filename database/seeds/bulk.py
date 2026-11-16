"""Bulk synthetic data for volume and load testing: python -m database.seeds.bulk --events 10000"""

import argparse
import time

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.db import SessionLocal

CITIES = ["Blacksburg", "Roanoke", "Salem", "Christiansburg", "Radford", "Lynchburg", "Richmond", "Norfolk"]
CATEGORIES = {"Music": ["Rock", "Country", "Jazz"], "Sports": ["Football", "Basketball"], "Arts & Theatre": ["Theatre", "Comedy"]}


def generate(session: Session, events: int = 10_000, venues: int = 200, snapshots: int = 5) -> dict[str, int]:
    session.execute(text("SELECT setseed(0.4604)"))
    category_ids = []
    for parent, children in CATEGORIES.items():
        parent_id = session.execute(text(
            "INSERT INTO categories (name) VALUES (:n) ON CONFLICT (parent_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id"
        ), {"n": parent}).scalar_one()
        for child in children:
            category_ids.append(session.execute(text(
                "INSERT INTO categories (name, parent_id) VALUES (:n, :p) "
                "ON CONFLICT (parent_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id"
            ), {"n": child, "p": parent_id}).scalar_one())

    venue_ids = session.execute(text("""
        INSERT INTO venues (name, city, state, postal_code, country, latitude, longitude, capacity)
        SELECT 'Bulk Venue ' || g, (CAST(:cities AS text[]))[1 + g % cardinality(CAST(:cities AS text[]))], 'VA', (24000 + g % 100)::text, 'US',
               round((36.8 + random() * 1.5)::numeric, 6), round((-81.0 + random() * 4)::numeric, 6), 500 + g * 10
        FROM generate_series(1, :n) g
        RETURNING id
    """), {"cities": CITIES, "n": venues}).scalars().all()

    session.execute(text("""
        INSERT INTO events (name, category_id, venue_id, starts_at, timezone, status)
        SELECT (ARRAY['Live', 'Tour', 'Night', 'Showcase', 'Festival'])[1 + g % 5] || ' ' || g,
               (CAST(:categories AS int[]))[1 + g % cardinality(CAST(:categories AS int[]))],
               (CAST(:venues AS bigint[]))[1 + g % cardinality(CAST(:venues AS bigint[]))],
               date_trunc('hour', now()) + make_interval(days => g % 120 - 10, hours => g % 7),
               'America/New_York',
               CASE WHEN g % 97 = 0 THEN 'cancelled' ELSE 'scheduled' END
        FROM generate_series(1, :n) g
    """), {"categories": category_ids, "venues": venue_ids, "n": events})

    session.execute(text("""
        INSERT INTO event_sources (event_id, source_code, external_id, status, sale_status, fetched_at)
        SELECT e.id, s.code, s.code || '-bulk-' || e.id, e.status, CASE WHEN e.status = 'cancelled' THEN 'cancelled' ELSE 'onsale' END, now()
        FROM events e
        CROSS JOIN (VALUES ('ticketmaster'), ('seatgeek')) s(code)
        WHERE e.name ~ ' [0-9]+$' AND NOT EXISTS (SELECT 1 FROM event_sources x WHERE x.event_id = e.id)
    """))

    session.execute(text("""
        INSERT INTO ticket_listings (event_id, source_code, min_price, max_price, currency, fetched_at)
        SELECT es.event_id, es.source_code, p.price, round(p.price * 3, 2), 'USD',
               now() - make_interval(days => k * 2, mins => (es.event_id % 60)::int)
        FROM event_sources es
        CROSS JOIN generate_series(0, :snapshots - 1) k
        CROSS JOIN LATERAL (SELECT round((10 + random() * 140)::numeric, 2) AS price) p
        WHERE es.external_id LIKE '%-bulk-%'
    """), {"snapshots": snapshots})
    session.execute(text("ANALYZE"))
    counts = session.execute(text(
        "SELECT (SELECT count(*) FROM events), (SELECT count(*) FROM ticket_listings), (SELECT count(*) FROM venues)"
    )).one()
    return {"events": counts[0], "listings": counts[1], "venues": counts[2]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate bulk synthetic events and price history")
    parser.add_argument("--events", type=int, default=10_000)
    args = parser.parse_args()
    started = time.perf_counter()
    with SessionLocal() as session:
        counts = generate(session, events=args.events)
        session.commit()
    print(f"Generated {counts} in {time.perf_counter() - started:.1f}s")
