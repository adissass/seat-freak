# Seed data

`seed.py` loads a deterministic demo dataset, and `scenarios.py` adds named demo paths on top of it. Dates are relative to the day you seed, so upcoming events and showtimes stay upcoming. Fixed historical and daylight-saving cases live in the tests, not in the seed.

```bash
backend/.venv/bin/python -m backend.cli seed           # refuses to run if any user exists, so existing data is never touched
backend/.venv/bin/python -m backend.cli seed --reset   # explicitly truncate everything (except sources) and reseed
```

## What is real and what isn't

| Data | Origin |
|---|---|
| Venues and theaters (names, addresses, coordinates) | real Blacksburg/Roanoke places |
| The 20 movies in `tmdb_movies.json` | real TMDB list metadata (contributed by Nate Obcemea). Runtime and IMDb id stay empty until a TMDB sync fills them. |
| Events, performers, users, saved items, alerts, orders | fictional |
| "Untitled Demo Feature (fictional)" | fictional movie with deliberately missing metadata |
| Every price | fictional estimates from the internal sources `seed`, `demo-seller-a` and `demo-seller-b` (all `kind = internal`). No seed price uses a real provider code, and TMDB and MovieGlu never supply ticket prices. |

Showtime prices are estimates per theater and format, with matinee pricing before 16:00. Keep seed data free of real credentials and personal information.

## Named scenarios

Each scenario event has an `event_sources` row with source `seed` and external id `scenario:<key>`. Find it with `scenario_event_id(session, "<key>")` or in SQL:

```sql
SELECT event_id FROM event_sources WHERE source_code = 'seed' AND external_id = 'scenario:multi-seller';
```

| Key | Event (days from seeding, local time) | Expected API / UI outcome |
|---|---|---|
| `multi-seller` | "Demo: Three Sellers, One Night", +3 d 19:30 | Three sellers: demo-seller-a $32.50, seed $34.00, demo-seller-b $35.00. Cheapest is $32.50 from demo-seller-a. |
| `unavailable-seller` | "Demo: Sold-Out Seller", +4 d 20:00 | demo-seller-a is `soldout` at $19.00 and demo-seller-b is `onsale` at $24.00. Ordering seller A's listing returns 409; seller B returns 201. Once #21 is merged, the cheapest offer is $24.00 from seller B and seller A shows `available: false`. |
| `no-price` | "Demo: Prices Not Announced", +10 d 19:00 | No listings: `cheapest_price` and `cheapest` are `null` (unknown, never $0). |
| `time-tba` | "Demo: Date Set, Time TBA", +6 d | `time_tba: true`, stored at local midnight America/New_York. Stays listed and orderable until that local day ends. |
| `late-night` | "Demo: Midnight Showcase", +7 d 23:30 | The UTC timestamp falls on the next calendar date; the UI must show the local date and the timezone. |
| `cancelled` | "Demo: Cancelled Show", +8 d 19:30 | `status: cancelled`; ordering returns 409. |
| `price-drop` | "Demo: Price Drop Watch", +14 d 19:00 | Price history $60 → $52 → $45 → $38 over nine days. |

| Movie | Expected outcome |
|---|---|
| "Untitled Demo Feature (fictional)" | No TMDB id, poster, overview, release date, runtime or genres. Two showtimes tomorrow: The Lyric Theatre 19:00 at $9.00, and Grandin Theatre 21:45 with **no price** (`price: null`, shown as unavailable). |

The demo user (`demo@example.com` / `password123`) also has one of each account state:
- **Saved:** `multi-seller`, `time-tba` and the fictional movie.
- **Alerts:** one triggered on `price-drop` (target $40, fired at $38), one armed on `late-night` (target $10), and one paused on `time-tba`.
- **Orders:** one confirmed on `multi-seller` (2 × $32.50 from seller A) and one cancelled on `late-night`.

The random part of the seed is unchanged: 14 events, 160 showtimes, and saves, alerts and orders for all six users. It's generated with a fixed random seed, so it's identical on every run.

## Try it on a disposable database

```bash
psql "postgresql://seatfreak:seatfreak@localhost:5433/postgres" -c "CREATE DATABASE seatfreak_demo"
export DATABASE_URL=postgresql+psycopg://seatfreak:seatfreak@localhost:5433/seatfreak_demo
backend/.venv/bin/alembic upgrade head
backend/.venv/bin/python -m backend.cli seed            # Seeded: users=6, ..., scenario_events=7, ...
backend/.venv/bin/python -m backend.cli seed            # "Database already has data; rerun with --reset ..." and nothing changes
backend/.venv/bin/python -m backend.cli seed --reset    # identical counts again
psql "postgresql://seatfreak:seatfreak@localhost:5433/postgres" -c "DROP DATABASE seatfreak_demo"
```

`backend/tests/test_seed.py` covers fresh seeding, refusing to reseed, and identical reset counts. `backend/tests/api/test_demo_scenarios.py` checks every outcome in the tables above through the API.

## Local booking scenarios

These are fictional local inventory and simulated payments, not provider reservations, real charges, or admission. Prices are local estimates; no provider supplies them. Find each event with `scenario_event_id`:

| Key | Local inventory | Example state |
|---|---|---|
| `booking-assigned` | Eight assigned seats at Moss Arts Center, $40 | Available seats, an active hold for Alex, an active resale by Demo, and a sold resale from Alex to Jordan. |
| `booking-ga` | Six GA units at Berglund Center, $25 | Available units, Demo's completed purchase, an expired hold, a stale active hold, and Alex's failed simulated payment. |
| `booking-movie` | Eight assigned seats at a local Lyric venue, $9 | Linked future screening and Jordan's completed simulated purchase. The local price is not a provider price. |
| `booking-unconfigured` | No local inventory | Discovery only; booking is disabled. |

All three configured events have a four-ticket per-user limit and allow resale. The movie's local venue has a fictional eight-seat capacity; it does not assert the real theater's layout. The existing unpriced Grandin showtime remains unlinked and discovery-only. Holds expire relative to seed time; a stale active record is deliberately included to exercise expiry handling. Sample resale records illustrate history and do not implement a resale service. Existing `demo@example.com`, `alex@example.com`, and `jordan@example.com` accounts use `password123`.

Normal seeding refuses to run when any user exists, preserving booking changes. `--reset` explicitly truncates the selected database (other than sources), including user bookings; use it only on a disposable demo database. Repeated resets produce identical counts, with dates relative to each seed day.
