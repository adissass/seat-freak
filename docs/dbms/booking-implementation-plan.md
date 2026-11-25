# Booking implementation plan — Issue #2

**Date:** November 21, 2026. **Status:** proposed implementation handoff; no booking code or migrations are included in #2.

**Foundation update (#45):** revision `0008` now adds the schema and
[typed API handoff](../booking-api-contract.md). #47 now implements the primary
booking service/API using the documented hold, quota, payment and cancellation
policies. #46 supplies seed data separately; connected UI, resale and admin remain
follow-ups. The original #2 audit remains a dated assessment of its inspected baseline.

## Direction and authority

Seat Freak is a local, simulated ticket-booking application for movies, concerts
and sports. Its main flow is **discover → choose a performance → select seats
or GA quantity → hold → simulated payment → confirmation → My Tickets**.
Owned tickets can be resold when the event permits it. Administration manages
events, venue layouts and reporting.

The [submitted milestone](../reference/conceptual-logical-ui-design.pdf), pages
1–5, specifies twelve entities and their constraints; pages 6–7 show customer
and admin flows; page 8 permits generated local inventory/showtimes and mocked
payments. These are original requirements, not newly invented stretch goals.
The user confirmed that seat selection is core. No instructor approval of
deviations is asserted. The policies below resolve details the milestone leaves
open; they are **working defaults for review**, not quotations from the PDF.

Keep FastAPI, PostgreSQL, the React foundation and the useful catalog/import,
authentication, CI and test work. Seller comparison is supplementary discovery
information; a provider price snapshot cannot be purchased as a local ticket.
No real payment, provider reservation or admission validity is claimed.

## Model and migration boundary

| Concept | Planned implementation and preserved behavior |
|---|---|
| User | Reuse accounts/roles; retain ownership filtering on every private operation. |
| Venue | Reuse catalog venues. Imported address/capacity may remain unknown; require complete, positive-capacity layout data before enabling local booking. This deliberately relaxes the PDF's unconditional venue requirements for unbookable imported records. |
| Event | One bookable occurrence, with venue/time, explicit movie/concert/sports type, positive per-user limit and resale flag. Retain existing timezone/TBA metadata; TBA or incomplete occurrences cannot publish bookable inventory. Existing theatre/other catalog records remain discoverable, without inventing a milestone event type. |
| Section / Seat | Reusable venue layout: assigned or GA sections with positive capacity; unique section name per venue and seat row/number per section. Assigned seats belong only to assigned sections. |
| Event_Section | Composite event/section identity with nonnegative local section price; section must belong to the event's venue. |
| Ticket | One inventory unit per occurrence: assigned tickets reference a physical seat; GA units have no seat. Unique non-null event/seat pair; valid event/section and seat/section pairs. Status available/sold/cancelled; nullable current owner. Never infer stock from seller listings. |
| Reserve_Seat | One ticket hold owned by a user, with expiry and active/completed/expired/cancelled status. Multiple holds in a checkout share an expiry. At most one active hold per ticket. Add immutable quoted price and optional resale identity to distinguish primary and resale purchases. |
| Order / Order_Item | Introduce `booking_orders` and `order_items` for pending/completed/failed/cancelled booking orders and per-ticket purchase prices. Unique order/ticket pair; a ticket may appear in successive historical resale orders. Do not make ticket ID globally unique in order items. |
| Payment | One record per booking order, matching its total, with pending/succeeded/failed status. Implement simulated payments first; Stripe test mode is optional. A retry after a failed payment starts a new order with a new hold. |
| Resale | Owner-created offer with positive price and active/sold/cancelled status. At most one active resale per ticket; purchase transfers the same ticket identity and preserves prior order history. |
| Existing orders | Keep `orders` and `/api/orders` readable as legacy selection records. Do not fabricate seats, ownership or payments for them. New booking uses a separate `/api/booking` contract. |
| Movies | Keep movie metadata, theaters and showtime discovery. Add nullable theater→venue and unique nullable showtime→event links for configured local screenings. A linked screening uses the same booking engine as a concert; unmapped showtimes remain discovery-only. Validate matching venue/time before publishing. |

Use additive Alembic revisions after the current head (`0007`), never rewrite
landed migrations. Backfill only defensible catalog facts; imported data without
a configured layout remains explicitly unbookable. Keep provider IDs separate
from canonical IDs. Layout/price sync must not silently move sold or held
inventory. Demonstrate upgrade with existing data as well as an empty database;
do not require resetting a developer database.

Use PostgreSQL checks, foreign keys and unique indexes for row constraints and
identities. Composite foreign keys should enforce event/section and seat/section
membership. Document and test how cross-row venue, section-mode and capacity
rules are enforced (constraint trigger or a single controlled publishing path);
ordinary CHECK constraints cannot enforce arbitrary cross-table rules. Capacity
counts include all issued inventory, so cancellation cannot accidentally permit
extra units to be generated. Record any service-only invariant as such.

## Booking lifecycle and working defaults

1. Public discovery identifies a configured occurrence and retrieves seat/GA
   inventory. Display server availability; choosing in the browser grants no
   ownership. Require login when requesting a hold.
2. The server acquires **all requested units or none**. Assigned selections use
   ticket IDs; GA uses section and quantity. A checkout contains one event.
   Working default: five-minute holds, using server/database time, with no
   automatic extension. Return hold IDs, quoted prices and expiry.
3. Confirmation accepts only the caller's active, unexpired holds. It verifies
   event status/time, ticket availability, price quote and purchase limit again.
   A simulated success atomically creates order/items/payment, completes holds
   and transfers ownership. A failed payment records a failed order/payment and
   releases the holds; the UI offers a fresh attempt without promising those
   seats are still available. Expired holds produce no purchase.
4. Confirmation retries require an idempotency key scoped to the user and the
   canonical confirmation request. Same key/payload returns the recorded result;
   different payload returns conflict. Replays cannot charge or allocate twice.
   A failed result is replayed, not converted into a later success under that key.
5. Confirmation and My Tickets read persisted booking records. Cancelling a
   checkout releases its holds. Completed booking cancellation is a separate,
   atomic operation: only the current owner, before the event, with no active
   resale/hold; cancel the ticket without returning it to stock in this first
   version. Preserve payment and order history; no refund system is implied.
6. Resale requires current ownership, a future event and its resale flag. A buyer
   holds the offer and confirms through the same transaction boundary. Recheck
   seller ownership and offer price/status; transfer ownership and mark the
   offer sold atomically. Reject self-purchases and editing/cancelling a held
   offer. A resale checkout initially contains one ticket.

Working limit policy: current owned tickets plus the user's unexpired primary
and resale purchase holds for that event cannot exceed its configured limit.
Do not count the same hold twice at confirmation. New configured events require
an explicit positive limit; the old endpoint's hardcoded 1–10 range is not the
event policy. Sold tickets leave the seller's ownership count after resale.

One booking service owns hold, release, confirmation, cancellation and resale
transitions; routes validate requests and call it. Keep transactions short:
**never keep a database lock open while a human checks out**. Persist holds and
lock inventory rows during transitions. Use a consistent lock order, including
user quota locks before ticket rows in ascending ID order; resale must include
both affected users in deterministic order. Recheck state after locks.

A partial unique index on active holds does not notice clock expiry. Before
replacing an expired hold, transition it under the ticket lock. Availability
queries ignore expired holds even if cleanup has not run. The ticket status
stays within the PDF's available/sold/cancelled set; held is derived state.
GA allocates existing ticket units, not an unchecked decrement of a client count.

Ticket ownership/status must agree: primary available units have no owner;
sold units have an owner; cancelled units are never selectable. An active resale
does not change the ticket to primary available. Primary and resale acquisition
must check these different states, then use the same hold/confirmation service.
Keep historical rows when users/events are retired; do not cascade-delete the
booking/payment/transfer evidence merely to remove a catalog or account record.

## Contract and frontend boundary

Define the new OpenAPI request/response models before parallel UI integration:
inventory by event; acquire/read/release own holds; confirm/read own booking
orders; own tickets; public resale discovery and owner resale management; admin
layout/publishing/report operations. Proposed namespace: `/api/booking`, with
admin operations under `/api/admin/booking`. Exact route shapes belong to the
contract PR, not an assertion that endpoints exist today.

Errors must distinguish unavailable selection, expired hold, changed offer,
limit exceeded, forbidden ownership and failed simulated payment. Use server
timestamps for the countdown and reconcile on refresh. Define integer-ID safety,
money/currency and response status behavior using existing contract conventions.
Do not fall back to fixture success when API mode fails.

Retain the approved brand and reusable React components. Replace the primary
seller-choice step with assigned-seat/GA selection; add countdown, expired/failed
states, persisted confirmation and My Tickets. Keep comparison views available
as catalog information. Movies use their linked occurrence, not a second
checkout implementation. Preserve a clearly labelled standalone demo mode.

## Dependency-aware implementation sequence

The user approved publication of the six follow-ups below. They are now in the
GitHub project **Todo**, unassigned; the existing #32 owns the booking UI.
Native blockers record completion prerequisites. Later slices may prepare the
independent portions described in their tickets without treating them as complete.

| Slice | Finish condition | Depends on / existing tickets |
|---|---|---|
| A. [#45 — Booking schema and contract](https://github.com/adissass/seat-freak/issues/45) | Additive migration, twelve-concept mapping, catalog bridges, enforced invariants and OpenAPI contract; old orders preserved. | #2 review/merge; includes decisions above. |
| B. [#46 — Booking seed](https://github.com/adissass/seat-freak/issues/46) | Assigned event, bounded GA event and linked movie screening; known prices, ownership, hold and resale examples; usable without API keys. | #45; extend the already merged #25/#40 seed work. |
| C. [#47 — Booking service](https://github.com/adissass/seat-freak/issues/47) | Atomic holds/confirmation/payment, quota and expiry handling, idempotency, ownership and focused PostgreSQL concurrency tests. | #45; reuse guarantees from merged #21/#22, not their price-snapshot order model. |
| D. [#32 — Booking UI vertical slice](https://github.com/adissass/seat-freak/issues/32) | Discover → assigned/GA choice → hold countdown → success/failure/expiry → persisted receipt and My Tickets. | #2, #27, #28, #45, #46, #47. #29 supplies the movie integration portion; event booking can proceed independently. |
| E. [#48 — Owned-ticket resale](https://github.com/adissass/seat-freak/issues/48) | Valid owner listing/edit/cancel and buyer transfer through the booking service; resale market and ticket-detail UI. | #45, #47 and #32 for the complete backend/UI flow. |
| F. [#49 — Admin and reports](https://github.com/adissass/seat-freak/issues/49) | Venue/section/seat setup, configured event policies/publishing, sales and resale reporting; protect existing held/sold inventory. | #45, #47 and #48 for full completion; non-resale work can begin before resale UI. |
| G. [#50 — Submission acceptance](https://github.com/adissass/seat-freak/issues/50) | End-to-end primary/resale/admin demo, user feedback and evaluated success measures; screen/descriptions PDF and final write-up evidence. | #46, #47, #32, #29, #48, #49. Evidence collection can start earlier. |

#10/#29 movie discovery can proceed while booking is built, preserving the
showtime-to-occurrence seam. #23 provider coverage must acknowledge generated
inventory; missing provider prices do not block B–D. #30/#31 saved items, #33
alerts and #34 URL state remain useful catalog work, but cannot replace booking.
No new assignees are chosen by this plan. Resale/admin remain milestone scope;
Stripe, real commerce and extra DBMS demonstrations are not prerequisites.

## Acceptance evidence

- Two buyers racing for one assigned ticket produce one winner; overlapping
  multi-seat requests cannot partially allocate. Different events can reuse a
  physical seat.
- GA demand cannot exceed generated capacity; simultaneous requests by the same
  user cannot bypass the event limit. Invalid venue/section/seat combinations fail.
- Expired, cancelled, foreign and replayed holds cannot create an extra sale.
  Failed confirmation rolls back all ownership changes; payment failure releases
  holds while retaining its failed result. Retry semantics cover concurrent calls.
- Resale races yield one buyer; a former owner cannot resell or cancel a
  transferred ticket. Order totals and line prices remain historical facts.
- Migration preserves legacy data; real PostgreSQL tests and existing CI pass.
  UI verifies keyboard seat selection, mobile layout, refresh, failure and expiry.
- Evaluate observed booking success, double-booking/oversell failures, user task
  feedback and representative query behavior. Collect screenshots and dataset/API
  provenance as implementation progresses; no need to demonstrate every DBMS topic.

## Completion boundary

#2 completes the diagnosis and reviewable plan. Implementation starts with A,
followed by B and C in parallel, then D. E and F finish the remaining submitted
scope before G. Review/merge the documentation before closing #2. Proposed
defaults and documented deviations still need team review. Publication of the
follow-ups does not approve every default or implement any booking behavior.
This PR changes documentation only; schema and runtime changes belong in the
linked implementation tickets. Existing CI failure #44 is tracked separately.
