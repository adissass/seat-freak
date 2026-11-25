# Seat Freak database schema

This describes the implemented catalog, legacy orders and revision `0008` booking foundation: 30 application tables and two listing views. Primary booking services/routes are implemented; resale and administration remain planned. See the [booking contract](booking-api-contract.md), [reconciliation](dbms/schema-reconciliation.md) and [implementation plan](dbms/booking-implementation-plan.md).

PostgreSQL 16. The source of truth is the Alembic migration in `database/migrations/versions/`. `database/schema.sql` is a `pg_dump` export of the same schema (regenerate it with `python -m backend.cli export-schema --docker seatfreak-db`).

Conventions: surrogate keys are `BIGINT GENERATED ALWAYS AS IDENTITY` (`INTEGER` for the small lookup tables), money is `NUMERIC(10,2)`, timestamps are `TIMESTAMPTZ`, currencies are ISO 4217 codes checked by `^[A-Z]{3}$`. Enumerated values are `VARCHAR` columns guarded by `CHECK ... IN (...)` rather than Postgres enums, so adding a value is a single constraint change.

## ER diagram

```mermaid
erDiagram
    sources ||--o{ venue_sources : "provides"
    sources ||--o{ event_sources : "provides"
    sources ||--o{ performer_sources : "provides"
    sources ||--o{ movie_sources : "provides"
    sources ||--o{ theaters : "provides"
    sources ||--o{ showtimes : "provides"
    sources ||--o{ ticket_listings : "priced by"
    sources ||--o{ sync_runs : "synced by"

    categories ||--o{ categories : "parent of"
    categories ||--o{ events : "classifies"
    venues ||--o{ venue_sources : "known as"
    venues ||--o{ events : "hosts"
    events ||--o{ event_sources : "known as"
    events ||--o{ event_performers : ""
    performers ||--o{ event_performers : ""
    performers ||--o{ performer_sources : "known as"

    movies ||--o{ movie_sources : "known as"
    movies ||--o{ movie_genres : ""
    genres ||--o{ movie_genres : ""
    movies ||--o{ showtimes : "screened at"
    theaters ||--o{ showtimes : "screens"

    events ||--o{ ticket_listings : "price snapshots"
    showtimes ||--o{ ticket_listings : "price snapshots"

    users ||--o{ saved_items : "saves"
    users ||--o{ price_alerts : "sets"
    users ||--o{ orders : "places"
    events ||--o{ saved_items : ""
    movies ||--o{ saved_items : ""
    events ||--o{ price_alerts : ""
    movies ||--o{ price_alerts : ""
    ticket_listings ||--o{ price_alerts : "triggered by"
    ticket_listings ||--o{ orders : "bought at"

    users {
        bigint id PK
        varchar email "unique on lower(email)"
        varchar password_hash
        varchar display_name
        varchar home_city
        boolean is_admin
        timestamptz created_at
    }
    sources {
        varchar code PK "ticketmaster, seatgeek, tmdb, movieglu, seed"
        varchar name
        varchar kind "events | movies | internal"
    }
    categories {
        int id PK
        varchar name "unique with parent_id (NULLS NOT DISTINCT)"
        int parent_id FK
    }
    venues {
        bigint id PK
        varchar name
        varchar address
        varchar city
        varchar state
        varchar postal_code
        char country
        numeric latitude
        numeric longitude
        int capacity
    }
    venue_sources {
        bigint id PK
        bigint venue_id FK
        varchar source_code FK "unique with external_id"
        varchar external_id
        text url
        timestamptz fetched_at
    }
    events {
        bigint id PK
        varchar name
        text description
        int category_id FK
        bigint venue_id FK
        timestamptz starts_at
        timestamptz ends_at
        varchar timezone
        boolean time_tba "date known, time not announced"
        timestamptz available_until "generated: starts_at, or the next local midnight if time_tba"
        varchar status "scheduled | cancelled | postponed | rescheduled"
        text image_url
        varchar event_type "nullable: movie | concert | sports"
        int max_tickets_per_user "nullable until configured"
        boolean resale_enabled "nullable until configured"
        boolean booking_enabled "default false; not a stock guarantee"
        timestamptz updated_at
    }
    event_sources {
        bigint id PK
        bigint event_id FK
        varchar source_code FK "unique with external_id"
        varchar external_id
        text url
        varchar status "this source's event status"
        varchar sale_status "onsale | offsale | soldout | cancelled | unknown"
        timestamptz fetched_at
    }
    performers {
        bigint id PK
        varchar name
        varchar performer_type
        text image_url
    }
    performer_sources {
        bigint id PK
        bigint performer_id FK
        varchar source_code FK "unique with external_id"
        varchar external_id
        text url
        timestamptz fetched_at
    }
    event_performers {
        bigint event_id PK, FK
        bigint performer_id PK, FK
        smallint billing_order
        boolean is_headliner
    }
    movies {
        bigint id PK
        int tmdb_id UK
        varchar imdb_id UK
        varchar title
        varchar original_title
        text overview
        varchar poster_path
        varchar backdrop_path
        date release_date
        int runtime_minutes
        numeric vote_average
        int vote_count
        varchar original_language
        timestamptz metadata_fetched_at
    }
    movie_sources {
        bigint id PK
        bigint movie_id FK
        varchar source_code FK "unique with external_id"
        varchar external_id
        timestamptz fetched_at
    }
    genres {
        int id PK
        int tmdb_id UK
        text name UK
    }
    movie_genres {
        bigint movie_id PK, FK
        int genre_id PK, FK
    }
    theaters {
        bigint id PK
        bigint venue_id FK "nullable local layout link"
        varchar source_code FK "unique with external_id"
        varchar external_id
        varchar name
        varchar address
        varchar city
        varchar state
        varchar postal_code
        numeric latitude
        numeric longitude
        timestamptz fetched_at
    }
    showtimes {
        bigint id PK
        bigint event_id FK, UK "nullable local occurrence link"
        bigint theater_id FK "unique with movie_id, starts_at, format"
        bigint movie_id FK
        timestamptz starts_at
        varchar format "standard | 3d | imax | dolby"
        varchar source_code FK
        varchar external_id
        text booking_url
        timestamptz fetched_at
    }
    ticket_listings {
        bigint id PK
        bigint event_id FK "exactly one of event_id, showtime_id"
        bigint showtime_id FK
        varchar source_code FK
        numeric min_price ">= 0"
        numeric max_price ">= min_price"
        char currency
        text url
        timestamptz fetched_at
    }
    saved_items {
        bigint id PK
        bigint user_id FK
        bigint event_id FK "exactly one of event_id, movie_id"
        bigint movie_id FK
        timestamptz created_at
    }
    price_alerts {
        bigint id PK
        bigint user_id FK
        bigint event_id FK "exactly one of event_id, movie_id"
        bigint movie_id FK
        numeric target_price "> 0"
        char currency
        boolean is_active
        timestamptz triggered_at
        bigint triggered_listing_id FK
        timestamptz created_at
    }
    orders {
        bigint id PK
        bigint user_id FK
        bigint listing_id FK
        int quantity "1..10"
        numeric unit_price
        char currency
        varchar status "pending | confirmed | cancelled"
        varchar idempotency_key "unique per user, optional"
        timestamptz created_at
    }
    sync_runs {
        bigint id PK
        varchar source_code FK
        varchar area "label shown in logs"
        numeric latitude "null when the area has no coordinates"
        numeric longitude
        int radius_miles "null on runs logged before migration 0005"
        timestamptz started_at
        timestamptz finished_at
        varchar status "running | ok | skipped | failed"
        int items_upserted
        text message
    }
```

## Booking foundation (revision 0008)

```mermaid
erDiagram
    venues ||--o{ sections : contains
    sections ||--o{ seats : labels
    events ||--o{ event_sections : allocates
    sections ||--o{ event_sections : offered_at
    event_sections ||--o{ tickets : stocks
    seats |o--o{ tickets : assigned_to
    users |o--o{ tickets : currently_owns
    users ||--o{ booking_orders : places
    events ||--o{ booking_orders : groups
    booking_orders ||--o{ order_items : contains
    tickets ||--o{ order_items : purchase_history
    booking_orders ||--o| payments : records
    users ||--o{ reserve_seat : holds
    tickets ||--o{ reserve_seat : reservation_history
    users ||--o{ resales : offers
    tickets ||--o{ resales : transfer_history
    resales |o--o{ reserve_seat : quotes
    resales |o--o{ order_items : identifies_transfer
    venues |o--o{ theaters : local_layout
    events |o--o| showtimes : configured_screening
```

`sections`, `seats`, `event_sections`, `tickets`, `reserve_seat`,
`booking_orders`, `order_items`, `payments` and `resales` implement the missing
relations. The original User/Venue/Event reuse their existing tables.
`booking_orders` deliberately does not reinterpret legacy `orders` as ownership.

Composite FKs prove common venue, seat/section and single-order event membership.
Locked triggers enforce layout/stock capacity, section modes, immutable ticket
identity and initial publish readiness. Partial unique indexes protect one active
hold/offer per ticket; ordinary uniqueness permits GA tickets with null seat IDs
and successive historical orders for the same ticket. Financial fields reject NaN.

See the [enforcement matrix](booking-api-contract.md#enforcement-and-remaining-service-work)
for what the future transaction/admin services must still enforce: expiry,
ownership/quota, locked confirmation/replay, totals/payment equality, safe edits
and resale eligibility. A generated schema is not a working checkout service.

## Design decisions

### Canonical entities with per-source identity tables

The same concert can come from Ticketmaster and SeatGeek with different IDs, names ("Bisons vs. Rails" / "Rails at Bisons") and slightly different venue coordinates. Each real-world thing is stored once (`venues`, `events`, `performers`, `movies`). Each source's identifier lives in a mapping table (`venue_sources`, `event_sources`, `performer_sources`, `movie_sources`) with `UNIQUE (source_code, external_id)`. Benefits:

- A re-sync is an exact lookup on `(source_code, external_id)`, so repeated syncs are idempotent.
- One event can carry listings from several sources, which is what makes side-by-side comparison possible.
- Nothing is lost when records are merged: every source's ID, URL, status, sale status and `fetched_at` stays in its own row.

`theaters` and `showtimes` only ever come from one source (MovieGlu or seed data), so they keep `(source_code, external_id)` inline.

### Cross-source matching rules

All rules live in `backend/sync/matching.py` (`MatchRules`). When a record arrives with an unseen `(source, external_id)`, the sync applies these rules in order:

1. **Venue:** same normalized city and state, then one of
   - coordinates within **0.5 km** and name similarity **≥ 0.5**;
   - an identical normalized name within **10 km**. Sources geocode venues differently: Ticketmaster places Lane Stadium about 4 km from its real location;
   - (if either side has no coordinates) name similarity **≥ 0.85**.
2. **Event:** same canonical venue, start times within **±2 hours**, and name similarity **≥ 0.6**. An event whose time isn't announced yet (`events.time_tba`, stored at local midnight) covers its whole local calendar day in the event's timezone (23, 24 or 25 hours across daylight-saving changes): it matches a timed listing of the same event on that date, and the announced time then replaces the placeholder. The end of that day is the generated column `events.available_until` (the next local midnight; `starts_at` for timed events), mirrored by `tba_day_end` in Python, and it is the one boundary used by matching, search, checkout and price alerts.
3. **Performer:** identical normalized name.

Name similarity is the mean of the overlap coefficient and the Jaccard index over lower-cased, accent-stripped word tokens, with filler words removed (`the`, `vs`, `at`, `with`, `feat`…). So "Bisons vs Rails" and "Rails at Bisons" score 1.0, while "Bisons vs Rails" and "Bisons vs Sentinels" score 0.42. When several candidates qualify, the highest score wins, then the closest start time, then the lowest id. The result is deterministic regardless of input order.

Two more rules keep merging safe:

- **A source never duplicates itself.** Rows that a source already links to are never match candidates for that same source. Without this, a source's 7pm and 9pm performances of "Hamlet", or two rooms of one arts center, would be merged.
- **Different performances stay apart.** Names marking different performances of one show (`early` vs `late`, `matinee` vs `evening`) never match, even inside the time window. A name with no such word can still match either one.
- **Syncs are serialized.** Each source's sync transaction takes a Postgres advisory lock (`pg_advisory_xact_lock`). Two sources syncing at once therefore can't both miss each other's uncommitted event and create duplicates.

The rules are measured against a labelled benchmark of real-format Ticketmaster and SeatGeek records: see [matching-benchmark.md](matching-benchmark.md).

Strings from external sources are trimmed to their column length on flush (the `FitsStrings` mixin), so an over-long name is stored truncated instead of dropping the record. Values typed by users are validated by the API instead and never trimmed silently.

When records are merged, the first source to create the event owns its name and start time. Later sources only fill empty fields. Each source's latest status is kept on its `event_sources` row, and the event takes the most severe one (cancelled, then postponed, then rescheduled, then scheduled). An event returns to scheduled once every source reports it as scheduled again. A source's status only changes when that source reports the event again: if a source stops listing an event, its last report stands, so a stale cancellation keeps the event cancelled rather than being silently overridden. Checkout and price alerts read the reconciled `events.status`.

### Append-only price history

`ticket_listings` is never updated. Each sync inserts a snapshot for an (event or showtime, source) only when the price or currency changed since the last snapshot. The source's `fetched_at` still records when the data was last checked. The view `current_listings` returns the latest snapshot per (event or showtime, source):

```sql
SELECT DISTINCT ON (event_id, showtime_id, source_code) ...
FROM ticket_listings
ORDER BY event_id, showtime_id, source_code, fetched_at DESC, id DESC;
```

Search, "cheapest", alerts and orders read the narrower view `available_listings` (below); event detail shows every seller's latest snapshot from `current_listings`. Price trends come from the full table (`docs/queries.sql` #2 and #3). The covering index `(event_id, showtime_id, source_code, fetched_at DESC, id DESC) INCLUDE (min_price, currency)` serves both. Event search joins the cheapest price with a `LATERAL ... LIMIT 1` per event instead of computing it for every event. With 10k events and 100k snapshots, the default search runs in about 0.5 ms of database time.

### Seller availability

A seller's latest snapshot stays in `current_listings` after the seller stops selling, because no new price arrives to replace it. The view `available_listings` (migration `0006`) keeps only the snapshots that can still be acted on. An event listing is excluded when every `event_sources` row for that event and the listing's source is `offsale`, `soldout` or `cancelled`. It stays available when at least one of those rows is `onsale` or `unknown`, or when the seller has no row at all (for example seed prices on an event another source created). Showtime listings have no sale status and are always available.

This one view is the policy: search summaries, the price filter and price sort, `GET /api/cheapest/events/{id}` (`cheapest` and `by_source`), price-alert evaluation and checkout all read it. An event whose sellers have all stopped selling has no cheapest offer (`null`, never zero) and can't trigger an alert or be ordered. Event detail still lists every seller, with its latest price, `sale_status` and an `available` flag computed by the same rule, so history stays visible without looking actionable. Cancelled and already started events keep their existing restrictions on top of this.

### One table, two kinds of target

A listing prices either an event or a showtime. A saved item or price alert refers to either an event or a movie. Each of these tables uses two nullable FKs plus `CHECK (num_nonnulls(a, b) = 1)`. That keeps real foreign keys and cascades, avoids a polymorphic `(type, id)` pair the database can't enforce, and lets live and seeded movie prices share one schema.

### Legacy orders reference the price snapshot

This section describes the preserved `/api/orders` selection flow. It grants
no local ticket ownership; future booking uses `booking_orders` and its lines.

An order points at the exact `ticket_listings` row the user bought, and the FK is `ON DELETE RESTRICT`, so purchased snapshots cannot be deleted. The event or showtime is reached through the listing rather than being stored again. `unit_price` and `currency` are copied onto the order because they are facts of the transaction (the listing's price range is not the price paid). The total is `quantity * unit_price` and is computed, not stored. An optional client `idempotency_key` (unique per user) makes a retried checkout return the original order instead of creating a second one; it lives on the order row, so it is recorded atomically with the order and only for orders that were created. The API only accepts orders on listings that are currently in `current_listings`, and only while that listing's own seller is selling: if the matching `event_sources` row for the listing's source is `offsale`, `soldout` or `cancelled`, the order is refused with a 409, even though the old price snapshot stays in the history. Another seller of the same event can still be ordered. `onsale` and `unknown` are both orderable, because Ticketmaster reports postponed events as `unknown` and most sources never send an explicit on-sale flag. Listings with no `event_sources` row for their seller (such as seed prices on events another source created) and showtime listings have no sale status and are orderable.

### Retry-safe simulated orders

Migration `0007` adds nullable `orders.idempotency_key` and a unique constraint on
`(user_id, idempotency_key)`. Legacy requests without a key retain their previous
behavior; multiple null keys are allowed. Keyed requests accept 1–128 printable
ASCII characters. Successful request identities remain attached to their orders.

The former local branch also used revision `0006` for order keys. Canonical `0007`
accepts that existing column/constraint and recreates the missing `available_listings`
view before proceeding to the booking migration. Its upgrade preserves existing
orders and keys; no manual stamping or database reset is required.

Before reading or inserting a keyed order, the API acquires a PostgreSQL
transaction-level advisory lock derived from the authenticated user and exact
key. Requests sharing that identity wait for the earlier transaction to finish,
then read its committed result. Exact user/key comparison is separate from the
64-bit lock hash; a hash collision can only serialize unrelated requests.
Transaction-scoped locks release on commit or rollback; see the
[PostgreSQL advisory-lock documentation](https://www.postgresql.org/docs/16/explicit-locking.html#ADVISORY-LOCKS).

The first successful request returns 201. The same key with the same listing ID
and quantity returns the original order with 200, including its current status
after cancellation. The same successful key with different details returns 409.
Replay lookup precedes price/availability validation, so recovering an order
still works after a price change or event start. Failed requests leave no order
or claimed successful key. The unique constraint independently protects the
database from duplicate identities. These guarantees apply to requests that send
the key; unkeyed legacy requests remain independent purchases.

### Movie prices

TMDB and MovieGlu do not publish ticket prices. Movie prices are seed-data estimates per theater and format, stored as normal `ticket_listings` rows with `source_code = 'seed'` (the `sources` row is labeled "Seed data (estimates)").

- Matinee pricing applies before 16:00 local time.
- 3D, IMAX and Dolby add a fixed surcharge.
- If a real price source appears later, it inserts listings with its own `source_code` and nothing else changes.
- "Cheapest" for a movie sorts by price, then distance (when a location is given), then start time.

### Caching and freshness

- **Area-level freshness:** every sync attempt writes a `sync_runs` row (ok, skipped, failed). A source is re-fetched for an area only when its last successful run for the same coverage is older than the TTL: 6 h for events and showtimes, 24 h for TMDB now-playing. Coverage is the city/state label plus the coordinates (rounded to 6 decimals, or none) and the radius, so a 5-mile sync never suppresses a 50-mile request and moved coordinates are fetched again. Runs logged before coverage was recorded have no radius and are never reused. `--force` always fetches.
- **Per-movie freshness:** metadata refreshes when `movies.metadata_fetched_at` is older than 7 days.
- **Missing credentials:** recorded as `skipped` with a warning, never an error.

### Normalization notes

- Repeating groups (performers, genres, source IDs, price snapshots) are separate tables, and M:N relationships use composite-key junctions. Normal-form claims depend on stated functional dependencies; derived values and transaction-price snapshots need explicit justification. See the reconciliation for the bounded analysis rather than a schema-wide 3NF certification.
- `venues` and `theaters` retain source location attributes together. Do not assume `postal_code → city, state` as a universal functional dependency: source city names and postal boundaries do not establish that rule. No postal-code decomposition is required without an actual invariant.
- `categories` is self-referencing (Music › Rock). `UNIQUE (parent_id, name) NULLS NOT DISTINCT` (PG 15+) also prevents two top-level categories with the same name.

### Indexes

| Index | Serves |
|---|---|
| `events (starts_at)`, `events (venue_id, starts_at)` | date-range search, cross-source match candidates |
| `venues (lower(city), state)`, `theaters (lower(city), state)` | city filters (case-insensitive) |
| `venues (postal_code)`, `theaters (postal_code)` | zip-code lookups |
| `ticket_listings (event_id, showtime_id, source_code, fetched_at DESC, id DESC) INCLUDE (min_price, currency)` and the showtime equivalent | Matches the `DISTINCT ON` order of `current_listings`, so the latest-per-source lookup for one event is an ordered index scan with no sort. The `INCLUDE` columns let the cheapest-price lookup run index-only. |
| `ticket_listings (min_price)` | price filters and sorting |
| `showtimes (movie_id, starts_at)`, `showtimes (theater_id, starts_at)` | showtimes for a movie or theater |
| `price_alerts (event_id, movie_id) WHERE is_active AND triggered_at IS NULL` | partial index: alert evaluation only scans pending alerts |
| `price_alerts UNIQUE (user_id, event_id)`, `UNIQUE (user_id, movie_id)` | one alert per user and item; concurrent duplicate creates get a 409 |
| `users (lower(email))` unique | case-insensitive login and uniqueness |
| `sync_runs (source_code, lower(area), started_at DESC)` | freshness checks |
| `performers (lower(name))`, `movies (lower(title))` | name lookups |
