# User feedback: customer booking usability

Changes address user feedback collected while using the application: resume an unfinished hold, consistent local ticket prices, clearer hierarchy/copy, Eastern customer timestamps, and identifiable movie booking actions.

## Proof using committed seed data

| Image | What it demonstrates |
| --- | --- |
| [Event desktop](event-desktop.png) / [event mobile](event-mobile.png) | The booking action and $40 local ticket price are primary. Mobile shows the ticket panel before artwork. Seller observations and alerts remain secondary. |
| [Resume desktop](resume-desktop.png) / [resume mobile](resume-mobile.png) | Two held tickets remain reachable after navigating to My Tickets and reloading; the server-checked countdown and original checkout link survive. |
| [Hold review](hold-review-desktop.png) | A consistent booking-progress indicator, Eastern event time, held quote and explicit confirmation/release actions. |
| [Movie showing](movie-showing-mobile.png) | A configured showing displays its actual $9 local price and a direct ticket-selection action, independent of a provider-price observation. |

These captures use React → FastAPI → a fresh, disposable seeded PostgreSQL database. Accounts, inventory and payments are simulated. They do not demonstrate live provider stock, charges or admission.

## Behavior and boundaries

- Active checkout records retain the existing user/hold IDs and idempotency key in this browser tab. Every resumed hold is read through the authenticated API. Unrelated pages show a resume link; a second primary/resale checkout requires an explicit choice. No confirmation happens automatically.
- Confirmation/release removes the corresponding record. Expiry replaces the countdown with a review message. Logout clears the tab's list but does not release server holds. Records are isolated by authenticated user; storage failure falls back to memory. Cross-device/server-side discovery of all unfinished checkouts is outside this change.
- Event summaries add separate `booking_enabled` / `booking_price` fields. Provider `cheapest_*` observations retain their meaning. Local price sorting/filtering matches the configured booking price; inventory and hold endpoints remain authoritative about availability.
- Customer timestamps use `America/New_York` and display ET, including EST/EDT changes. Database instants, eligibility checks and UTC admin-report filter windows are unchanged.
- The booking indicator names selection, hold review and result. Primary booking precedes optional seller information/alerts, with less technical copy. Movies use the same inventory-backed entry component; unconfigured showings remain unbookable.

Cancellation/restocking, demo prefixes/layout sizes, footer mode indication, admin permissions and provider coverage are unchanged.

## Verification

New browser coverage checks hold navigation/reload, original checkout recovery, intentional additional primary/resale selection, expiry, logout/account switching, and catalog local-price presentation on desktop/mobile. Existing lost-response/idempotency, clock-skew, quota, cancellation, movie and account-isolation tests remain.

The real-API smoke suite now has nine scenarios. The booking scenario leaves checkout, reloads My Tickets and resumes the identical URL before confirming. A public scenario verifies a catalog card with no provider price still displays its $40 booking price, and finds the seeded linked movie showing's $9 action. All nine passed together locally.

Backend regression coverage verifies local/provider prices remain separate, local-price filtering/counts agree, and cancelled units contribute no local price. The full run reached 100% line/branch coverage; the bulk-sync timing test exceeded its budget under concurrent local load and passed alone in 14.4 seconds. Client unit tests and both frontend production builds also passed.

Run `npm test` and `npm run test:e2e` from `frontend/`. Real-API checks use `SEATFREAK_SMOKE_API=http://127.0.0.1:8001/api npm run test:e2e -- --project=api-smoke` with a disposable migrated/seeded backend, because the other smoke cases consume inventory.

The final local browser run passed all 139 other checks; an existing demo navigation test reversed controls before its destination page committed. Waiting for the destination heading retained its assertions and passed six focused desktop/mobile repeat executions. CI runs the complete 140-check browser suite.

CI caught a confirmation/navigation race that could resurrect a cleared resume banner. Closed checkout keys now reject late route updates for the lifetime of the tab session. The existing end-to-end assertion that confirmation removes the banner remains; 16 repeated desktop/mobile navigation, expiry and account-isolation checks passed after the correction.
