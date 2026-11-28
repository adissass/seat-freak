# Issue #34 — shareable event filters

Nate's `07f0149` change already implements the event URL behavior. This follow-up verifies the remaining acceptance criteria and documents the contract; it changes no production components or API behavior.

## Screenshots

- [Desktop filtered results](filters-seeded-desktop.png) and [mobile filtered results](filters-seeded-mobile.png): actual React → FastAPI → PostgreSQL responses using the committed `Demo: Price Drop Watch` scenario. The shared URL includes search, city, category, price sort and both date bounds. The scenario date is relative to seeding.
- [Mobile reversed-date error](reversed-dates-mobile.png): mocked catalog test verifies an editable validation error, no invalid catalog request, and recovery after correcting the end date.

These are stored, illustrative seed prices. No external provider or production data was used.

## Acceptance coverage

`frontend/tests/api.spec.js` adds three scenarios, each on desktop and mobile:

1. Restore all filters and the effective API query from a shared URL, including Eastern fall-DST bounds. Reload, Next/Previous, Back/Forward, and a detail-page reload/filtered return retain the right page and filters.
2. Typing search/city drafts causes no request or history entry. Search commits once. Search, category, sort and either date reset pagination; Clear returns to defaults.
3. Unknown parameters/private booking keys, unsupported category/sort, malformed dates and invalid offsets normalize away. Valid canonical values, text-length limits and numeric offset normalization are retained. Reversed valid dates block the API request and remain editable.

The existing spring-DST/date and stale-response tests remain. The catalog fixture now allows a larger result total and echoes the requested offset so pagination is exercised without generating dozens of fake events.

`frontend/tests/api-smoke.spec.js` adds a public, read-only seeded discovery flow. It verifies restored results after reload/detail return and browser history; all eight seeded API scenarios passed together locally.

## Local validation

26 client unit tests, 134 desktop/mobile browser checks, all eight real seeded API scenarios together, and both demo/API production builds passed. The eight smoke cases intentionally skip in the offline browser run.

## Reproduce

From `frontend/`:

- `npm test`
- `npm run test:e2e`
- `npm run build` and `VITE_DATA_MODE=api npm run build`
- With a disposable migrated/seeded API: `SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api npm run test:e2e -- --project=api-smoke`

Use a disposable database for the full smoke suite: the other booking/resale scenarios consume inventory. This issue adds no dependencies, migrations, private URL state or new filter system.
