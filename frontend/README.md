# Seat Freak frontend

React + TypeScript + Vite, with the existing Record Store Index design.
Two explicit data modes keep backend data separate from fictional fixtures.

From the repository root:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
npm --prefix frontend run build
npm --prefix frontend test
```

## Connect to PostgreSQL through the API

Configure the repository-root `.env` using the root README. Vite reads it through
`envDir: ".."`. Do not expose database credentials, provider tokens, or the JWT
secret through a `VITE_` variable.

```env
VITE_DATA_MODE=api
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

With Python 3.12+ and Docker installed, run from the repository root:

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
docker compose up -d db
backend/.venv/bin/alembic upgrade head
backend/.venv/bin/python -m backend.cli seed
backend/.venv/bin/uvicorn backend.main:app --reload
```

Seeding is only needed for a new database; it refuses to run if users exist.
Do not use `--reset` on data you want to retain. The shared database is
`seatfreak` on localhost:5433. It already imports the 20 movies from Nate's
snapshot. The earlier standalone `movie_demo` database on port 55432 is separate.

In a second terminal:

```bash
npm --prefix frontend ci --include=dev
npm --prefix frontend run dev
```

Open http://localhost:5173. Vite uses a strict port because the backend CORS
configuration allows localhost/127.0.0.1 on port 5173. Stop another process on
that port rather than silently switching to an origin the backend rejects.

API-mode routes:

- `/`: server-filtered, paginated event browsing.
- `/events/:id`: event details, stored price history, and seller offers.
- `/movies`: movie browsing and title/genre search.
- `/movies/:id`: details and showtimes filtered by ZIP, day, and radius.
- `/login` and `/register`: account access; registration requires a separate login.
- `/saved`: persisted saved events and movies.
- `/book/events/:id`: assigned seats or bounded GA selection, server-owned holds and simulated confirmation. Linked movie screenings use this same event route.
- `/bookings/:id`: persisted local booking receipt, recorded payment result and eligible cancellation.
- `/my-tickets`: owned/cancelled local tickets and paginated booking history.
- `/resale`: public owner-ticket marketplace; event details link to `/resale?event_id=...`.
- `/admin/booking`: administrator-only venue/section/seat setup, event/screening publication and stored sales/resale reports. See [admin workflow](../docs/booking-administration.md).
- `/resale/mine`: signed-in listing price edits, cancellation and transfer history. Create an offer from an eligible owned ticket in My Tickets.
- `/alerts`: persisted provider-price alerts with pause, resume, reset, and delete actions. Creation and resume evaluate unmatched active alerts; reset clears the historical match and evaluates again. Previously matched price/date remain historical even when a current offer disappears. Seed/demo-seller prices are labelled illustrative estimates; alerts do not reserve tickets, report local stock, or grant ownership.
- `/checkout/events/:id?listing=...` and `/checkout/movies/:id?listing=...&day=...`:
  legacy simulated selection checkout, retained for compatibility. Discovery never uses provider listing IDs as local ticket inventory.
- `/orders` and `/orders/:id`: persisted orders, receipts, and eligible cancellations.

Event discovery links preserve `q`, `city`, `category`, `sort`, `from`, `to`, and
`offset` through reload and browser history. Search commits the text drafts;
other filter changes apply immediately and reset pagination. Dates use Eastern
local days. Unknown/malformed parameters are removed; reversed date ranges show
an editable error. Event details retain a Back to filtered events link, including
after reload. Discovery URLs contain no private booking state.

Browsing is public. Protected actions return users to the intended page after
login. Tokens use `sessionStorage` and are validated with `/auth/me` on reload;
if storage is unavailable, login works in memory with an explanatory message.
Sign-out/401/expiry clears account state. Logged-out users never see cached orders
or saved items from the previous account. Logout does not revoke a server token.

### Local booking

Search **Demo: Assigned Seats**, **Demo: General Admission** or **Demo: Movie Screening**
in the committed seed. Open the event and choose tickets. Imported/unconfigured
events stay discovery-only; a linked movie showing still checks local inventory.
The standalone demo mode below is independent of this persisted API flow.

Customer timestamps display Eastern Time (EST/EDT), while stored instants and admin report date windows remain unchanged. Catalog cards prefer the separate local booking price for configured events; provider observations remain separate. Linked movie showings display the same inventory-backed price and ticket action.

Unfinished checkout links and their server-checked countdowns remain visible across navigation and reload in the same browser tab. Starting another primary or resale booking requires an explicit choice while a known hold remains active. Successful confirmation/release removes the link; logout clears the tab’s saved checkout list without releasing server holds. If browser storage is unavailable, navigation works in memory but the list cannot survive reload. This is not cross-device checkout discovery.

Seat clicks are not reservations. Sign in, select tickets and request a hold.
The server returns the quote and five-minute expiry; the countdown conservatively
subtracts request time and rechecks when the tab regains focus. Release holds
explicitly or let them expire; navigating away does not release or extend them.
Confirmation collects no card details. Inspect the recorded status: a failed
simulated payment releases holds and needs a fresh selection and key.

The checkout URL retains non-secret user/hold IDs, an idempotency key and whether
confirmation was attempted. Reload reads only caller-owned holds. Nothing is
confirmed automatically: after an uncertain response, choose **Recover booking
result** to send the same canonical hold set and key, even after expiry or event
unconfiguration. Another account cannot reuse the checkout. An uncertain hold
acquisition has no returned IDs to recover; the UI explains the five-minute
expiry and requires an explicit availability refresh rather than automatic retry.

Receipts read stored order-line prices/payment results. My Tickets shows current
ownership; cancelled tickets and payment/order history remain readable. Whole-order
cancellation requires current ownership, a future event and no active offer/hold;
the server enforces this and does not restock or issue refunds.

Owner resale reuses this checkout. List a future, eligible owned ticket at a
positive USD price; another account can hold the offer and confirm a simulated
transfer. Held offers cannot be edited/cancelled, and buyers cannot purchase
their own offers. Primary stock can be sold out while a resale ticket is still
available. Expiry/failure retains seller ownership; success transfers the same
ticket and preserves both accounts' order/payment history. There are no real
charges, seller payouts or refunds. [Resale proof and test coverage](../docs/evidence/issue-48/README.md).

Failure/conflict/expiry cases run with controlled API responses in desktop/mobile
browser tests. `SEATFREAK_SMOKE_API` smoke tests use a disposable migrated/seeded
PostgreSQL backend for assigned/GA/screening purchases, reload, cancellation,
account isolation and two competing buyers. These tests consume local inventory
and create synthetic users/orders; use a fresh disposable seed, not a working
database. [Screenshots and acceptance evidence](../docs/evidence/issue-32/README.md).

API failures show recovery states and never switch silently to demo fixtures.
Missing runtimes/prices remain unknown. Prices labeled `seed` are illustrative.
USD checkout uses integer cents for preview arithmetic and the server's persisted
total for receipts. Other currencies remain visible but cannot be checked out.
Unavailable sources cannot be selected; the backend still validates every order.

Apply current migrations (`alembic upgrade head`) before using legacy checkout. Each confirmation sends an
`Idempotency-Key`; the server returns the existing order for repeated matching
submissions and rejects different details under an already successful key.

Before sending, checkout saves the key, authenticated user ID, listing ID, and
quantity in the current URL (`order_key`, `order_user`, `order_listing`, and
`order_quantity`). These are non-secret request identifiers, not credentials.
This survives refresh/back without depending on browser storage. Bearer tokens
never appear in URLs. A restored attempt does not send a POST automatically:
choose **Retry same order** to recover its receipt. Recovery also works after
the original offer becomes unavailable or the order is cancelled. Definitive
404/409 errors require returning to comparison. An explicit **Start another
order** action clears the previous identity before a separate purchase.

## Standalone demo mode

Set `VITE_DATA_MODE=demo` and restart Vite to use the original fixture-based slice.
An unset mode also defaults to demo. Invalid modes or missing API configuration
show a configuration error. Demo mode makes no backend/authentication requests.

- `/`: search, filter, and sort the demo lineup.
- `/events/hollow-pines`: compare sellers and save an event.
- `/checkout/hollow-pines?listing=hp-a`: adjust quantity and confirm a demo order.
- `/confirmation`: see the receipt after checkout.
- `/saved`: view saved events for the current session.
- `/components`: inspect shared controls, product components, and state examples.
- `/movies`: search movies by title and filter by genre (`?q=` and `?genre=` are shareable).
- `/movies/signal`: movie details and nearby showtimes. ZIP, distance and day filter the fixtures and are kept in the URL (`?zip=24015&radius=5&day=YYYY-MM-DD`).
- `/movies/kestrel`: a movie with no poster, release date, runtime, genres or synopsis.
- `/movies/stage-fright?zip=24015&radius=5`: a showtime whose price is unavailable (shown as such, never $0).
- `/movies/not-a-movie`: unknown movie recovery.

### Movie fixtures

`src/data/movies.ts` holds the fictional movies, real local theaters, demo ZIP origins and showtimes. `src/data/movie-source.ts` is the only thing screens call: async `listMovies`, `getMovie` and `findShowtimes`, with simulated latency so loading states are real.

Limitations of the fixtures:

- **Locations:** only four ZIP codes are known: 24060 Blacksburg, 24061 Virginia Tech, 24073 Christiansburg and 24015 Roanoke. Any other 5-digit ZIP gets an explicit "not covered" message. There's no geocoding and no location permission.
- **Schedule:** showtimes are relative to today in Eastern Time for the next 7 days. Times are shown with "ET", and release dates are calendar dates with no timezone shift.
- **Prices:** prices are illustrative estimates, and `null` means unavailable.
- **Posters:** they're local SVGs, and two movies deliberately have none.

### API integration boundary (#29)

Keep `movie-source.ts` fixture-only. API mode already uses the canonical movie/detail/showtime endpoints in `api-catalog.tsx`; do not replace the standalone demo with backend calls or add another request layer.

#29 still owns validation of API location/date controls, returned metadata and configured screening links against its full acceptance criteria. Unknown ZIPs return 422, missing prices remain `null`, and provider observations never promise local stock. Seat/GA booking and the shared screening checkout belong to #32.

Saved items and the latest receipt live in React memory and reset on reload.
The demo checkout does not take payment, reserve inventory, or save an order
to the database. API mode retains legacy simulated selection orders; neither frontend mode issues real admission tickets.

## Component boundaries

| Directory                  | Responsibility                                                            |
| -------------------------- | ------------------------------------------------------------------------- |
| `src/components/ui/`       | Official shadcn components using Base UI; shared control styles live here |
| `src/components/events/`   | Event cards/posters, saved controls, seller selection, order summary      |
| `src/components/layout/`   | Wordmark, navigation, footer, route focus handling                        |
| `src/pages/`               | Screen composition and route-specific state                               |
| `src/data/events.ts`       | Typed demo fixtures and shared date/money formatting                      |
| `src/lib/demo-context.tsx` | Session-only saved items and simulated receipt                            |
| `src/lib/api.ts`           | Typed API client, configuration, safe IDs, date/currency helpers          |
| `src/lib/auth-context.tsx` | Login restoration, bearer tokens, account generation guards               |
| `src/lib/use-resource.ts`  | Abortable resource loading and stale-response protection                  |
| `src/pages/api-*.tsx`      | API-backed catalogs, account features, checkout, and receipts             |
| `src/style.css`            | Brand tokens, bundled fonts, responsive product layouts                   |

The shadcn controls are source files in this repo. Use their variants instead of
restyling each screen. Build product components by composing those controls;
the component gallery uses the same components as the browsing flow.

The proposed integration decisions and endpoint examples are in
[the frontend API contract](../docs/frontend-api-contract.md).

The official unmodified TMDB logo in `src/assets/tmdb-logo.svg` comes from
[TMDB's approved assets](https://www.themoviedb.org/about/logos-attribution).
The API footer's Credits section includes the required attribution notice.

## Client tests

`npm --prefix frontend test` runs 18 server-free tests against the real API client and checkout identity helpers:
configuration isolation, HTTP errors, 204 responses, auth headers, safe IDs,
price/date handling, redirect validation, durable recovery identity, and matching
keys/bodies on explicit retries. It does not make network requests.

## Browser smoke tests

One-time browser installation, then run from `frontend/`:

```bash
npx playwright install chromium
npm run test:e2e
```

The runner starts isolated Vite servers on 4175 (demo) and 4176 (API) and includes
Desktop/mobile projects cover demo and API flows. API tests intercept HTTP responses, so they need no
running backend and do not modify PostgreSQL. They cover movie discovery,
server filters, login/registration, saved items, alerts, persisted receipts,
cancellation, missing prices, expired credentials, failed/stale submissions,
double confirmation, and recovery after a committed order's response is lost.
The original demo tests remain separate. Screenshot evidence is written to the
ignored `frontend/test-results/` directory. These tests do not replace checking
the running PostgreSQL-backed app using the setup above.

Event date filters use America/New_York local-day bounds, including DST changes. Provider observations do not allocate local tickets; discovery keeps seat/GA checkout pending under #32. Existing legacy selection-order routes remain available for compatibility, separately from discovery.

For a real browser/API smoke check, migrate and seed a **disposable** database, start FastAPI on port 8000, then run:

```bash
SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api npx playwright test --project=api-smoke
```

This sends actual catalog, registration and login requests; it creates a synthetic account. Ordinary browser tests skip these two opt-in cases. CI's `frontend against the seeded API` job creates its own database and runs them. See [PR reconciliation](../docs/frontend-pr-reconciliation.md) for #55/#56 coverage and ticket boundaries.

Backend idempotency and real concurrency tests (with the PostgreSQL database running):

```bash
backend/.venv/bin/python -m pytest --no-cov backend/tests/api/test_order_idempotency.py
backend/.venv/bin/python -m pytest --no-cov backend/tests/stress/test_concurrency.py -k 'retries_share or key_reuse or different_keys'
```

The existing test harness recreates its dedicated test database. Use the
configured test database, never an application database containing data you need.

For static hosting, configure a fallback to `index.html` so direct route links
work; Vite's development and preview servers already provide this behavior.

### Movie showtime links

API movie details accept `zip` (five digits or ZIP+4), `day` (`YYYY-MM-DD`),
and `radius_miles` (1–200, including decimals; default 25). For example:
`/movies/2?zip=24060&day=2026-12-01&radius_miles=50`.
Valid links normalize whitespace/numeric formatting without adding browser-history
entries. Malformed, duplicate or unsupported filters block the showtime request;
correct the fields or use **Clear showtime filters**. Reload and Back/Forward
restore valid filters. The server decides whether a ZIP is known and whether a
calendar day is within its configured timezone's one-year window; errors and
network retry stay explicit. No location permission is requested automatically.

API movie catalog cards use the same account watchlist as movie details. Save
controls include the movie title in their accessible name; selection is restored
from the server on reload. The Saved page keeps its single removal control.
Event and movie target IDs remain distinct even when their numeric values match.
