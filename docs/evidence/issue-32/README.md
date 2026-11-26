# Primary booking UI — #32

The React API mode now connects configured events and linked movie screenings to
the existing `/api/booking` service. The standalone demo and legacy price-selection
orders remain separate; neither can stand in for a successful local booking.

```text
event / linked screening → assigned seats or GA → caller-owned hold
→ server quote + countdown → simulated confirmation → stored receipt → My Tickets
```

## Acceptance evidence

| Requirement                         | Evidence                                                                                                                                                                                                                                                                                                                           |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Assigned/GA discovery and selection | Event detail checks public inventory. Unconfigured imports remain discovery-only. Controls use inventory ticket/section IDs, labelled keyboard-operable buttons and bounded GA quantities. Positions are schematic; row/seat labels are authoritative.                                                                             |
| All-or-none holds and expiry        | Acquire sends one selection to the atomic backend; conflict never produces a success screen. Reload reads caller-owned holds. Countdown uses server timestamps and conservatively subtracts request/elapsed time; focus/visibility rechecks state. Release is explicit; leaving does not extend/release a hold.                    |
| Safe confirmation retry             | URL retains account, sorted distinct hold IDs, idempotency key and attempted state. It contains no credentials. Double clicks send once; reload never submits automatically. A lost success is recovered with identical key/body, including after holds complete or event configuration changes. A fresh selection gets a new key. |
| Failure and uncertain outcomes      | Controlled desktop/mobile cases cover selection/quota conflicts, changed quotes/events, expiry, failed payment, 401 and account change, network uncertainty, and rejected cancellation. A lost acquire response explains that unseen holds expire and requires an explicit availability refresh.                                   |
| Persisted receipt/My Tickets        | Receipts read booking orders and recorded line/payment amounts, independent of current provider prices. My Tickets reads caller-owned tickets, with row/seat or GA, occurrence/timezone, cancellation state and paginated booking history. Another account cannot read the receipt or reuse checkout recovery details.             |
| Cancellation policy                 | Explicit confirmation calls the existing whole-order cancellation endpoint. Server ownership/time/resale/hold rules remain authoritative. History/payment rows survive; tickets are not restocked and no refund is implied.                                                                                                        |
| Shared movie flow                   | Nullable `booking_event_id` links a configured showing into the same inventory/hold/receipt flow, even when no provider price exists. The next screen verifies bookability. Unlinked showings do not invent local inventory.                                                                                                       |
| Regression and setup                | Existing catalog/auth/legacy/demo tests remain. Setup, transitional routes and recovery behavior are documented in `frontend/README.md`. No new dependency, backend endpoint or migration.                                                                                                                                         |

## Reproduce

Local validation: **25 unit tests**, **82 desktop/mobile browser tests**, and
**3 real seeded-API smoke tests** passed. Both demo and API production builds
passed. [Design evidence review](design-review.md) records the scoped visual verdict.

Start with the standard frontend dependencies and Playwright browser installed.
Use a **fresh, disposable migrated/seeded PostgreSQL backend** for the real smoke:
the booking test creates synthetic accounts, purchases/cancels generated tickets,
and consumes stock. Do not point it at working data or repeatedly reuse depleted
inventory. No provider API keys are required.

```sh
npm --prefix frontend test
npm --prefix frontend run build
# Also compile the API-mode production bundle:
VITE_DATA_MODE=api VITE_API_BASE_URL=http://127.0.0.1:8000/api npm --prefix frontend run build
cd frontend
npx playwright test
SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api npx playwright test --project=api-smoke
```

The ordinary browser run is offline; the three real-API tests are opt-in. Smoke
uses real requests/responses through a test-only transport bridge for the Vite
test ports. Its booking scenario purchases assigned/GA/movie tickets, reloads a
hold and receipt, cancels, checks account isolation, and races two browser
contexts for one seat: exactly one acquires it. The loser sees the server conflict.

Failure/expiry UI tests use controlled API responses/browser time. The existing
PostgreSQL booking tests separately exercise real expiry, transaction races and
payment failure. Production `simulate_payment()` currently succeeds; this PR does
not add a public failure switch, real card collection or payment integration.

## Proof images

Captured from this branch at 1440px desktop and 390px mobile against a dedicated
PostgreSQL 17 database populated with the committed seed. Fonts and transitions
settled before capture. These are synthetic accounts, generated stock and
simulated transactions; no tokens/passwords are shown. Playwright also attaches
the original PNGs to each smoke run.

1. [Assigned seats selected; sold/held states and estimate](01-assigned-selection-desktop.png).
2. [Reloaded caller-owned holds, server countdown and quote](02-held-quote-desktop.png).
3. [Persisted successful receipt after reload](03-confirmation-desktop.png).
4. [My Tickets with recorded prices and booking history](04-my-tickets-mobile.png).
5. [Cancelled receipt retaining original payment/history](05-cancelled-booking-mobile.png).
6. [GA hold and quote](06-ga-hold-mobile.png).
7. [Linked movie using the shared seat selection](07-movie-selection-mobile.png).

Resale (#48), administration/reports (#49), broader movie acceptance (#29), URL
discovery state (#34) and final user/submission evidence (#50) remain separate.
Live provider imports, real purchases and admission entitlement are not tested or claimed.
