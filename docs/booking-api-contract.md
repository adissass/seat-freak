# Local booking contract — #45

## What exists now

Revision `0008` adds the booking data foundation and preserves every existing
catalog/legacy-order record. Imported events default to `booking_enabled=false`;
their type, purchase limit and resale policy stay unknown until explicitly set.
No stock, holds, ownership or payments are invented by migration.

The live movie/showtime and cheapest-movie responses now include nullable
`booking_event_id`, mapped from `showtimes.event_id`. A non-null ID is a link,
**not proof that booking is enabled or tickets are available**. All price and
external booking-link behavior remains unchanged.

The [planned OpenAPI artifact](booking-openapi.json) is generated from
[`backend/schemas/booking.py`](../backend/schemas/booking.py) and
[`backend/booking_contract.py`](../backend/booking_contract.py). It is a handoff,
not the live application's `/api/openapi.json`. Primary inventory, holds, orders, and owned tickets are mounted
under `/api/booking`, including resale discovery/management and shared resale holds/confirmation;
admin layout, publication, screening-link and report routes are mounted under `/api/admin/booking`. #46 supplies
representative local booking data.

Regenerate the artifact from the repo root:

```bash
backend/.venv/bin/python -m backend.booking_contract
```

The contract test detects drift between the generator and committed JSON and
checks its schema references, access policy and operation IDs.

## Submitted concepts and physical mapping

| Submitted concept | Implemented foundation |
|---|---|
| User | Existing `users`: `display_name` and `is_admin` represent name/role. |
| Venue | Existing `venues`; incomplete imported venues remain discovery-only. |
| Event | Existing `events` plus nullable movie/concert/sports type, positive purchase limit, nullable resale policy and disabled-by-default booking flag. |
| Section / Seat | `sections` and `seats` model a reusable, bounded venue layout with assigned/GA modes. |
| Event_Section | `event_sections` allocates a section to an occurrence and supplies its local base price. Its repeated `venue_id` proves common venue membership through two composite FKs. |
| Ticket | `tickets` is per-event local inventory, separate from provider `ticket_listings`. Assigned units reference physical seats; GA units do not. |
| Order / Order_Item | `booking_orders` / `order_items`, separate from legacy `orders`. Repeated `event_id` on each line enforces a single event per order; optional `resale_id` preserves transfer provenance for reports. |
| Payment | `payments`: one simulated/test payment result per booking order. |
| Resale | `resales`: owner offers for existing tickets, not provider seller comparison. |
| Reserve_Seat | `reserve_seat`: per-ticket holds with user, expiry, quoted price, status and optional resale identity. |

Theater→venue and unique nullable showtime→event references link configured
movie screenings to the same inventory model. Unlinked showtimes and imported
events continue to work for discovery. PostgreSQL `TIMESTAMPTZ` plus the event's
timezone retains the submitted date/time meaning. Existing categories are not
used to guess booking event types.

## Enforcement and remaining service work

| Rule | Enforced here | Still required in the service |
|---|---|---|
| Layout identity | Unique section per venue and row/seat per section. Composite FKs enforce event/section venue and ticket/seat section membership. | Authorize configuration changes and protect labels/layout edits affecting held/sold tickets. |
| Capacity and mode | Locked PostgreSQL triggers bound section capacities by venue, seats by assigned-section capacity and ticket units by per-event section capacity. Cancelled units still count. Populated section modes cannot change. | Allocate existing GA units; never manufacture stock during checkout. |
| Assigned uniqueness | Unique event/non-null seat; ticket event/section/seat identity cannot be changed in place. | Lock the chosen units and reject competing selections all-or-none. |
| Publish readiness | Enabling booking requires explicit policies, complete venue/address, known future start and local stock. A movie requires a linked screening with matching venue/time; linked screenings cannot publish as concert/sports. | Revalidate at every inventory/hold/confirm operation. The flag is configuration, not a clock-driven availability promise. Admin/sync edits must not invalidate published layouts/links or existing transactions. |
| Ownership | Sold tickets require an owner; primary available tickets have no owner. Restrict FKs preserve ticket/order/payment history. | Check current ownership, per-user event quota, cancellation and resale eligibility under locks. Raw table access is not an authorized booking service. |
| Active holds/resales | Partial unique indexes allow only one active row per ticket. Hold/resale ticket pairs must agree; quotes and prices are finite/nonnegative (resale positive). | A partial index does not expire rows. Transition stale active holds before replacement; read availability using server time. Verify seller, quote and resale policy before transfer. |
| Order history and retries | Unique user/idempotency key, stored request fingerprint, single-event lines, unique order/ticket pair, order-unique payment. A ticket may recur in later resale orders. | Canonicalize request, compare fingerprints, record result, atomically persist all lines/payment/ownership/hold transitions and replay safely. Verify totals/payment amount match. |

Trigger row locks serialize layout/stock generation, not human checkout. They
do not implement the service transaction. #47 must use deterministic user/ticket
lock ordering, short transactions and ownership/expiry checks. #49 must validate
all edits, not assume that a once-published flag makes later changes safe.

## Planned wire rules

- Base URL `/api`; JWT bearer authentication matches existing accounts. Public:
  inventory and active resale discovery. User: own holds/orders/tickets/offers.
  Admin: layout, event policy/publishing, screening links and reports. Own-resource
  reads return 404 for foreign/unknown IDs; admin authorization rejects with 403.
- IDs remain positive signed-64-bit JSON integers, matching the existing API.
  Body IDs reject booleans and coercion. Frontend adapters must reject values
  outside `Number.isSafeInteger`; this ticket does not change the legacy wire
  format. Names are bounded, NUL-free and trimmed; configured times are aware.
- Booking money serializes as **decimal strings**, unlike legacy price responses
  that serialize numbers. USD is the first local currency. Persisted monetary
  columns are finite `NUMERIC(10,2)`; don't recompute historical prices from
  current listings. Stripe test records are representable, but confirmation
  accepts only `payment_method="simulated"` in the initial contract.
- A hold request is exactly one tagged selection: `assigned` (event + distinct
  ticket IDs), `ga` (event + section + quantity), or `resale` (offer ID). At most
  100 units/hold IDs per request is a transport bound; the event quota is checked
  separately. Acquisition and confirmation are atomic per submitted selection.
- Read holds with repeated query keys: `GET /booking/holds?hold_ids=1&hold_ids=2`.
  Read/release validates the complete requested set belongs to the caller; no
  partial disclosure/success. Responses include server time and hold expiry.
- Confirmation requires a non-space printable-ASCII `Idempotency-Key` of 1–128
  characters. Canonical fingerprint: SHA-256 of the sorted hold IDs and payment
  method in a documented deterministic encoding. Compare it within the user/key
  scope before normal availability validation. First persisted result returns
  201, identical replay 200, different request with same key 409. A failed payment
  is a persisted `failed` order/payment result, not a successful purchase; clients
  must inspect status, not just HTTP 201. Replays return the same failed result.
- Inventory `held` is derived from active **unexpired** reservations, never a
  persisted Ticket status. GA responses expose available counts; assigned
  sections expose per-ticket seat state. Do not expose other buyers' identities.
- Recoverable conflicts use HTTP 409 and `detail: {code, message}` with the
  declared booking error codes. Request validation uses FastAPI's 422 field-error
  list; auth/not-found errors follow existing HTTP conventions.
- Collection pagination is limit 1–100 (default 20), offset 0–1,000,000 (default
  0). Public resale collection lists active offers, optionally by event; signed-in
  `/booking/resales/mine` includes the caller's historical offers. Register that
  static path before the ID route when implementing it. Reports use an inclusive
  start/exclusive end timestamp range (`end > start`), completed orders/recorded
  amounts and separate primary/resale counts.

The five-minute hold, quota accounting, failed-payment release and cancellation
policies in the [booking plan](dbms/booking-implementation-plan.md) remain working
defaults to review for #47. No TTL, real charge, automatic purchase or policy
approval is hidden in this migration.

## Upgrade, downgrade and validation

Use the normal `alembic upgrade head`; no reset is needed. Revision `0008`
backfills only the disabled booking flag and adds nullable catalog bridges.
Legacy routes, identities and orders are preserved.

Downgrade is supported while the new foundation is unused. It refuses to discard
local layouts, booking transactions, links or explicit event configuration;
the failed downgrade rolls back transactionally. Back up and deliberately remove
that new data/configuration before an intentional downgrade. Do not erase real
working data merely to exercise the migration test.

Tests cover empty upgrade/down/up, populated legacy upgrade, guarded downgrade,
invalid cross-table relationships, mode/capacity/publication checks, active
hold/offer uniqueness, transfer provenance, contract validation and concurrent
GA generation/holds. These schema tests complement the primary booking service and API tests.

### Local validation snapshot

- Python 3.12.1 / PostgreSQL 17.4: **767 backend tests passed**, 100% line and
  branch coverage, including existing stress/performance checks.
- Ruff passed for changed Python files; `alembic check` found no ORM/migration
  changes after upgrading an empty disposable database to `0008`.
- The regenerated SQL export restored into a second empty disposable database:
  30 tables, two views, columns, keys, indexes and checks agree. PostgreSQL
  re-rendered enum-array casts in 15 CHECK displays and `available_listings`;
  their names/literals and behavior agree. All five guard-function bodies match.
- Both databases rejected a GA seat and returned the same eligible seller price
  in a rollback-only probe. Tests never reset the application database.
- PostgreSQL 16 / Python 3.13 GitHub CI is not verified for this branch. The
  existing main CI timing issue #44 remains a separate investigation. No
  frontend code changed and browser tests were not rerun for this backend slice.

## Primary booking implementation

Holds expire five minutes after server time measured after lock acquisition. Quota counts
sold owned tickets and unexpired holds; cancelled retained-owner tickets do not count.
Confirmation checks a user-scoped idempotency key before validating hold state and stores
failed payments as failed orders. Totals exceeding NUMERIC(10,2) are rejected.
Cancellation preserves historical payment and ownership rows and does not restock.
Resale-kind holds bind a single offer and quote. Buyer/seller user locks are acquired
in ID order before ticket locks. Confirmation rechecks ownership, offer state/price,
event policy and buyer quota, then transfers the same ticket and marks the offer sold
atomically. Failure/expiry retains seller ownership; held offers cannot be edited or
cancelled. The public market excludes held/ineligible offers; `/booking/resales/mine`
retains the seller's historical listings. Prior order/payment rows remain unchanged.

Owned ticket history remains readable after event unconfiguration. If its timezone is
missing or invalid, responses use UTC for the existing aware start instant; absent resale
permission is reported as false. Readiness checks use current parent metadata snapshots;
Venue, Theater and Showtime rows are not locked by booking mutations. Safe concurrent
editing of these settings belongs to the administration work in #49.
