# Frontend integration contract — v1

Event summaries additionally expose `booking_enabled` and nullable `booking_price` (minimum price of available-state local primary ticket units). Catalog price sorting/filtering uses that local price for configured booking events and the provider minimum otherwise. Existing `cheapest_price`, `currency`, and `cheapest_source` remain provider observations. Holds are derived state: this price is not a reservation or availability promise; `/booking/events/{id}/inventory` remains authoritative.


Status: existing catalog/legacy-order contract from #20. Eligibility (#21) and legacy-order retries (#22) are now implemented; API-backed React catalog, authentication and legacy-order screens are implemented. The [booking plan](dbms/booking-implementation-plan.md) supersedes comparison-only checkout as the product target. Primary booking endpoints are mounted separately under `/api/booking`; see the [booking contract](booking-api-contract.md). React booking screens remain pending.

Issue #45 adds the [typed planned booking contract](booking-api-contract.md) and
[standalone OpenAPI artifact](booking-openapi.json). Its primary booking subset
is now live; the resale/admin subset remains planned.

The [frontend PR reconciliation](frontend-pr-reconciliation.md) keeps one request/session implementation. API discovery shows provider prices separately from local inventory and no longer starts listing-based checkout; existing legacy selection routes/history remain for compatibility. Seat/GA booking screens belong to #32. Event date filters use America/New_York local-day bounds.
Current showtime/cheapest-movie responses add nullable `booking_event_id`; it
identifies a configured occurrence link, not available local inventory. #29
should preserve the link for #32 and keep null/unconfigured screenings discovery-only.

## Sources and ownership
OpenAPI at /api/openapi.json and backend/schemas/ define the wire shapes. This contract adds UI interpretation and lifecycle decisions. #21 owns eligible-offer queries; #22 owns order idempotency; #27/#28/#29/#30–#34 own frontend integration. No DB schema change is required for #20.

## Modes and local setup
Current frontend: explicit demo/API modes. `.env.example` selects API mode; an unset mode defaults to demo. `src/lib/api.ts`, the auth provider, and API route pages implement backend requests. No fixture fallback occurs after API failures.

Target for #27: VITE_DATA_MODE=demo|api, default demo; reject invalid values visibly. API mode requires VITE_API_BASE_URL (existing example: http://127.0.0.1:8000/api). Keep /api exactly once. Do not send auth or product requests in demo mode. No automatic fixture fallback after API failures. Separate demo IDs/state from API/account state.

Seeded API setup follows README: configure .env/JWT_SECRET, start Docker PostgreSQL, install backend dependencies, alembic upgrade head, backend.cli seed, then uvicorn backend.main:app --reload. Seed reset is destructive and optional. API mode uses these seeded responses; demo mode remains isolated. Vite reads the repository .env; never expose provider keys/JWT_SECRET using a VITE_ prefix.

## Navigation and identifiers
Events is the default public route; Movies is a separate discovery section. Event categories are filters, not separate top-level products. Browsing remains public. Require login only for saved items, alerts and simulated checkout, then return to a validated same-origin app path.

Use canonical API IDs for resources; provider external_id is not an application ID. Existing wire IDs are positive JSON integers, with BIGINT validation up to 2^63-1. Route parameters are strings. Frontend adapters must reject unsafe numeric IDs with Number.isSafeInteger rather than rounding them; arbitrary 64-bit numeric JSON IDs are a known interoperability limitation requiring a separate wire-format decision before supporting that range. Do not change all IDs in #20.

Event listing_id identifies a price snapshot, not a seat or an event. Watchlist DELETE uses the saved-item id. Event and movie IDs may numerically overlap; include item type in keys. A receipt route can retrieve the signed-in user's GET /orders list and select its id: no GET /orders/{id} endpoint exists today.

## Endpoint map (relative to /api)
| Area | Current endpoints | Important behavior |
|---|---|---|
| Authentication | POST /auth/register, POST /auth/login, GET /auth/me | Register returns UserOut (201), not a token. Login returns TokenOut (200). |
| Events | GET /events, GET /events/{id} | Catalog is Page[EventSummary]; details include sources and price history. |
| Comparison | GET /cheapest/events/{id} | cheapest can be null; by_source holds only sellers still selling (see #21). |
| Movies | GET /movies, GET /movies/{id}, GET /movies/{id}/showtimes | Catalog is paginated; showtimes are an array. Missing metadata/prices remain null. |
| Movie comparison | GET /cheapest/movies/{id} | Movie estimates are not verified seller quotes. |
| Saved items | GET/POST /watchlist, DELETE /watchlist/{savedItemId} | Target has exactly one of event_id/movie_id. DELETE returns 204, no JSON. |
| Alerts | GET/POST /alerts, POST /alerts/{id}/pause or /resume or /reset, DELETE /alerts/{id} | Creation/reset/resume may trigger immediately; pause preserves historical trigger data. |
| Orders | GET/POST /orders, POST /orders/{id}/cancel | Authenticated simulated orders; 1–10 tickets; cancellation eligibility is checked server-side. |

Event query: q, city, state, start, end, category (category or parent name), max_price, sort=date|price, order=asc|desc, limit=1..100 (default 20), offset=0..1000000. start defaults to now. There is no event ZIP/radius endpoint and no category-list endpoint; do not invent controls that require them. Store supported filters in the URL in #34.

Movie query: q, genre (name), limit/offset as above; ordered by release date then id. Showtime query: lat+lon together, or zip; coordinates take precedence when both are provided, so the UI should send only one location method. radius_miles >0..200 (default 25); optional local YYYY-MM-DD day within 366 days; default next seven days; limit=1..200 (default 50). ZIP lookup uses known database venues/theaters, not an external geocoder. Unknown ZIP is 422. Showtime day boundaries use backend LOCAL_TIMEZONE.

## Authentication decision for #28
Use Authorization: Bearer <access_token>. Store the access token in sessionStorage under seatfreak.accessToken and mirror account state in memory. No localStorage or URL tokens. Restore after a reload by calling /auth/me before showing protected account data; public browsing must remain usable during validation. If storage is unavailable, use in-memory authentication for that page and explain that reload signs out.

Register, then explicitly log in; do not assume registration authenticates. Read JWT exp only as a scheduling hint; the server remains authoritative. Default lifetime is 24 hours and is configurable. On expiry or a protected-request 401, clear credentials/account caches, preserve a safe intended action, and prompt login. Do not run that global handler for failed login credentials.

Logout is client-side clearing, not server revocation. Tokens remain valid until expiry; there is no refresh-token or logout/revoke endpoint. Use a generation/account guard so late responses cannot repopulate signed-out or another user's state. sessionStorage is readable by same-origin JavaScript: this is the chosen limited course-demo persistence tradeoff, not a production authentication design.

## Money, provenance and availability
Money fields are JSON numbers serialized from DB Decimal; keep existing wire compatibility. For supported two-decimal prices, normalize to integer minor units once and calculate quantity totals there; final persisted totals come from OrderOut. Display currency explicitly. Do not assume every ISO currency has two minor digits; unsupported currency behavior must be explicit, not silently converted. Compare offers only within the same currency. Backend multi-currency ranking is not guaranteed by today's cheapest endpoints: the initial seed/demo is USD; mixed-currency results must not be advertised as one globally comparable cheapest offer.

null price means unknown; null current_price/cheapest means no quoted/eligible offer. Never coerce missing values to zero. min_price is a starting price, not a guaranteed exact-seat quote or fee-inclusive total. source=seed means illustrative estimated pricing. Source name alone does not prove live availability or provider access. Labels should say current stored price, seed estimate, or unavailable as appropriate.

PriceOut.fetched_at is the price snapshot timestamp; unchanged-price syncs can leave it older than the source's last fetched_at. Keep those meanings distinct. EventSourceOut.sale_status describes source availability; multiple source rows from one seller can exist. EventSourceOut.available is the centralized policy (#21) applied per seller: use it rather than reimplementing the rule in React.

Existing checkout permits onsale/unknown or no matching status row, and permits a seller while any matching source link is available; offsale/soldout/cancelled-only sellers are rejected. Cancelled/started events and started showtimes are rejected. Unknown is not a verification claim. History must remain visible without making unavailable offers actionable. Search summaries, price filter/sort, cheapest and alert eligibility apply the same policy (#21): an unavailable seller's last price stays in event detail and history but is never offered as cheapest, used for alerts or orderable.

Do not invent fees, ticket ownership, reservations, refunds or real payments. API order totals are the simulated unit_price times quantity.

## Dates and minimal response additions in #20
Timestamp fields are ISO 8601 with offsets. For timed events, format them in the returned IANA timezone; when it is missing, display and label UTC rather than guessing the browser/venue zone. TBA events follow the separate local-date rule below. A movie release_date is YYYY-MM-DD: preserve it as a calendar date, never convert midnight UTC through the browser timezone.

EventDetail already returns timezone and time_tba. Add nullable timezone to EventSummary (including watchlist summaries) so discovery uses the same context. When time_tba=true, derive the calendar date in the returned timezone, or America/New_York if it is missing, matching the backend's TBA availability boundary. Display that date plus Time TBA, never midnight as the advertised showtime. This TBA rule overrides the UTC fallback for timed events and applies consistently to discovery, saved items, details and receipts.

Add timezone to ShowtimeOut using configured LOCAL_TIMEZONE, matching the current showtime date/filter interpretation. This is the application interpretation, not newly verified per-theater source metadata; supporting theaters in different zones requires its own data-model decision.

Add timezone and time_tba to OrderOut. Event receipts use the referenced event's context; showtime receipts use LOCAL_TIMEZONE and time_tba=false. Existing order metadata is joined from the current catalog; a receipt preserves price/quantity but does not promise immutable historical event metadata.

These are additive response fields only. No migration, endpoint replacement or frontend screen integration belongs in #20.

## Response examples
Illustrative values, not evidence of a live seller or stable seed IDs. Full response shapes remain in OpenAPI. These examples are projections unless marked as complete.

Complete paginated empty result:
```json
{"total":0,"limit":20,"offset":0,"items":[]}
```

Event summary projection after the additive timezone field:
```json
{"id":1,"starts_at":"2026-11-20T00:30:00Z","timezone":"America/New_York","time_tba":false,"cheapest_price":32.5,"currency":"USD","cheapest_source":"seed"}
```

Unknown-price comparison (complete):
```json
{"event_id":1,"event_name":"Example event","cheapest":null,"by_source":[]}
```

Unavailable source projection; history may still contain a price:
```json
{"source":"ticketmaster","sale_status":"soldout","available":false,"current_price":null}
```

Complete protected-request 401:
```json
{"detail":"Not authenticated"}
```
Header: WWW-Authenticate: Bearer. Login failure instead returns detail Invalid email or password.

Complete existing unavailable-seller 409:
```json
{"detail":"This seller is no longer selling tickets for this event"}
```

422 can be a FastAPI validation detail array (loc/msg/type plus optional context) or an explicit detail string, e.g.:
```json
{"detail":"Provide both lat and lon"}
```

Order response projection after the additive fields:
```json
{"id":1,"listing_id":7,"item_type":"event","quantity":2,"unit_price":32.5,"total_price":65.0,"currency":"USD","status":"confirmed","timezone":"America/New_York","time_tba":false}
```

Frontend request helper: check HTTP status before treating data as success, handle 204 without JSON parsing, normalize string/array detail without dumping validation input/context into the UI, and offer useful generic errors for network/non-JSON/5xx failures. Do not log credentials. 403 is permission denial, 404 missing/not-owned/stale price, 409 state conflict, 422 invalid input. Refresh affected data and require a new explicit selection when seller/price changes.

## Order retry contract (implemented in #22, canonical migration 0007)
POST /orders body stays {"listing_id":7,"quantity":2}. New UI submissions send Idempotency-Key: <crypto.randomUUID()>; the backend accepts printable ASCII keys of 1–128 characters. Missing keys retain legacy behavior; the new checkout UI always supplies one.

Key uniqueness is per authenticated user and normalized request (listing_id, quantity). First successful request returns 201 and OrderOut. A replay of the same user/key/body returns 200 and the same order id with its current persisted status, even if the listing later changes or the order was cancelled. It must never create a replacement order. Concurrent identical requests settle on that single order transaction.

Reusing a successful key with a different listing/quantity returns 409:
```json
{"detail":"Idempotency key reused with different order details"}
```
Invalid key format returns 422. Different users' keys do not reveal one another's data. New intentional purchases require new keys. Persist successful key/request identity atomically with the order; failed attempts do not permanently claim a successful replay. Keep successful replay identity for the lifetime of the order; no expiry/cleanup service is required for this project.

Generate and retain the key before sending. Retry uncertain submissions with the same key; changing listing/quantity is a new explicit submission. The key is stored on the order row (`orders.idempotency_key`, unique per user), so it exists exactly when the order does: a request that fails validation, availability or a 404 claims nothing and the same key can be used again. A transaction-scoped advisory lock serializes the exact user/key before validation; the unique index independently enforces identity. One request returns 201, the rest return 200 with the same order. Apply migrations through 0008 before running the combined application.

Example: `POST /api/orders` with `Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000` and `{"listing_id":7,"quantity":2}` returns 201 with order 41; sending it again returns 200 with order 41; sending the same key with `"quantity":3` returns 409; sending `Idempotency-Key: ` (empty) returns 422.

The frontend saves `order_key`, `order_user`, `order_listing`, and `order_quantity` in the current URL before sending. These non-secret request identifiers survive refresh/back and do not depend on sessionStorage. Bearer tokens never appear in the URL. Reloading a pending attempt displays recovery controls without submitting automatically. Explicit retries preserve the original key/body even if a stored price becomes stale; the server can return an already committed order. A different signed-in user or offer cannot silently reuse the saved attempt. An explicit Start another order action clears the old identity and allows a separate purchase with a new key. Network/5xx failures allow retry; definite 4xx failures require reselecting from comparison. There is no automatic POST retry loop.

## Verification and handoff
#20: validate additive fields through OpenAPI and actual API responses, including non-default timezone, missing source timezone, TBA event, ordinary event, showtime receipt and watchlist summary. Existing API tests and full backend coverage gate must pass after approval/implementation. Link this document from frontend/README.md and README.md.

#27/#28 implement mode/networking and authentication; merged #22 supplies legacy-order replay semantics and merged #21 supplies seller eligibility consistency. Those implementations must match these decisions or update the contract explicitly in their PRs. #2 still governs course-scope reconciliation.
