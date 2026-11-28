# Issue #33 — provider-price alert acceptance

This follow-up preserves Nate's provider-price/history presentation already on main and completes its event-specific acceptance coverage.

## Proof

- [Desktop historical match](alert-seeded-desktop.png) and [mobile historical match](alert-seeded-mobile.png): real React → FastAPI → PostgreSQL requests using the committed `Demo: Price Drop Watch` seed. A $40 threshold immediately records the stored $38 observation; it survives reload, pause and resume. Reset re-evaluates the same stored price, and deletion returns to the empty state.
- [Mobile failed deletion](alert-error-mobile.png): deliberately mocked HTTP 503. The paused alert and historical match remain visible; the same browser test retries successfully.

The screenshots use synthetic accounts and illustrative seed prices. They demonstrate stored provider observations, not live seller pricing or local ticket inventory. The mocked failure image predates the final wording expansion explicitly stating that alerts do not reserve seats or grant ownership; the seeded images show the final wording.

## Local results

- 26 client unit tests passed.
- 128 desktop/mobile browser checks passed; seven seeded tests intentionally skip without the smoke API environment.
- Six existing real-API smoke scenarios passed together; the new seventh alert scenario passed separately against the same disposable seeded PostgreSQL database.
- Both demo and API production builds passed.

## Committed checks

`frontend/tests/api.spec.js` runs the following on desktop and mobile:

- Immediate match; pause/resume preserves its original observation when the current offer disappears.
- Reset clears stale history; resume/reset evaluate newly eligible prices.
- Invalid thresholds never submit; duplicate/create/pause/delete failures preserve state and remain retryable.
- An expired action removes private rows and the session; another account starts empty.
- A delayed previous-account response cannot repopulate alerts after logout/account switching.

`frontend/tests/api-smoke.spec.js` adds the real seeded lifecycle above to the existing API smoke suite. Existing movie alert coverage remains in place.

Run unit checks with `npm test`, browser checks with `npm run test:e2e`, and the seeded checks with `SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api npm run test:e2e -- --project=api-smoke` from `frontend/`. Seeded smoke requires a disposable migrated/seeded API because other scenarios purchase inventory.

No email/SMS/push, live-provider polling, stock alert, reservation or ownership behavior is added.

## CI navigation-test correction

The first CI run passed both backend jobs and all seven seeded API scenarios, but the existing movie-filter history test failed on mobile. A focused repeat reproduced it 10/12 times: the test reversed navigation after URL mutation but before React committed the submitted radius/request. Waiting for the radius-200 showtime request before Back keeps the existing assertions and passed 12/12 repeat runs. No catalog product code changed.
