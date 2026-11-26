# Booking administration

Run the migrated backend and React **API mode**, then sign in with an administrator.
The committed demo seed provides `admin@example.com` / `admin12345` for local use.
Open **Admin** in the navigation (`/admin/booking`). Every API operation under
`/api/admin/booking` independently requires `is_admin`; hiding the link is not authorization.

## Configure admission

1. **Layouts:** create a complete venue (name, address, city, positive capacity).
   Add assigned-seat and/or GA sections. Their combined capacities cannot exceed
   the venue. Assigned sections need distinct row/seat labels, exactly matching
   section capacity before publishing. GA sections have quantities, not labels.
   Select a record to edit its draft; use **New venue/section/seat** to add another.
2. **Events:** create or select an imported event and supply its venue ID, type,
   exact future start, display timezone, per-user ticket limit and resale policy.
   The datetime input uses **your device's local timezone**; the IANA field controls
   display. Imported metadata does not configure admission automatically.
3. Allocate the venue's section IDs and a USD unit price to this occurrence.
   For a movie, select an existing screening, map its theater to the venue, then
   link it to this movie event. Screening and event need the same exact start
   instant and venue. Theater mappings are fixed once configured.
4. **Publish inventory** validates the complete configuration and issues stock.
   **View booking inventory** opens the customer seat/GA flow. Drafts never sell.

Publication is bounded to **1,000 generated tickets per event**. This is a class
demo stock limit, not a realistic venue map or provider inventory. Repeated and
concurrent publications reuse existing units, including cancelled ones; they
cannot duplicate assigned seats or replenish GA stock. A failed publication
rolls back new tickets. Venue-first row locks serialize configuration changes;
PostgreSQL constraints/triggers enforce capacity, mode and identity as well.

## Safe edits and cancellation

Issued tickets freeze their event details, prices, section and seat labels, and
venue metadata. Screening links cannot change when either event has issued stock.
Admin endpoints reject these changes with a recoverable `409`; they do not delete
tickets, move active holds, rewrite quotes or erase historical orders.
Provider sync still records source observations and prices, but preserves the
local event's name, time, timezone and status after stock is issued (even if
booking is later disabled). Provider cancellation remains a source observation;
it does not automatically cancel local admission.

There is no admin event cancellation/reschedule/refund operation in this slice.
Create a new layout/occurrence rather than overwriting issued admission. Customer
whole-order cancellation retains the existing before-start/current-owner checks,
rejects active resales/transferred tickets, and records cancelled tickets without
restocking or processing a refund. Database access outside these services is not
an authorized admin workflow.

## Reports

**Reports** uses UTC order **creation** dates: inclusive start, exclusive end.
The paginated API requires timezone-aware `start` and `end`, with end after start.
Each event row separates completed primary and resale order counts and sums the
persisted `booking_orders.total_amount`. Resale classification comes from stored
`order_items.resale_id`, never today's provider or resale asking price.
Failed, cancelled and pending order counts appear separately, with their amounts
excluded from completed totals. A later cancellation changes that creation
window's current-status report; it is not a historical status snapshot.

These generated USD records demonstrate transaction/report correctness. They
are not commercial revenue, profit, refunds, seller payouts or real admissions.
Legacy selection orders/provider listings are excluded. The seed includes
representative primary, resale and failed activity; API/browser tests also
exercise cancellation.

## Verification

PostgreSQL API tests cover authorization on every admin operation, invalid drafts,
capacity/mode/venue constraints, linked screenings, immutable held/sold/cancelled
history, recorded totals and date boundaries. A four-request publish race verifies
one bounded assigned/GA inventory. Browser tests cover validation, permission/error/
empty states; real seeded smoke checks create a mixed layout, publish admission,
open customer inventory, link/publish a movie screening and render reports.
