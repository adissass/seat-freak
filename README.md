# Seat Freak

Discover movies, concerts and sports, select seats or GA tickets, and complete a simulated booking. Developed for **CS4604: Database Management Systems** at Virginia Tech.

**Current implementation:** API-backed catalogs, accounts, saves, alerts and local assigned-seat/GA booking through the React frontend and FastAPI/PostgreSQL backend. Booking includes holds, simulated payment, persisted receipts, My Tickets and eligible cancellation; linked movie screenings share the same flow. Owner resale includes listing management, a public market and safe ticket transfers. Admin screens configure venue layouts, event/screening inventory and stored sales/resale reports. Legacy selection orders and the separate fixture demo remain available. External catalog data is cached; local stock is generated, with no real charge or admission tickets.

Revision `0008` adds the booking database foundation and a [typed API handoff](docs/booking-api-contract.md). Primary booking API routes and React screens are live; see the [booking walkthrough and recovery rules](frontend/README.md#local-booking). The broader planned OpenAPI artifact is separate from the live API.

See [product scope](PRD.md), the [schema reconciliation](docs/dbms/schema-reconciliation.md), the [booking implementation plan](docs/dbms/booking-implementation-plan.md), and the [project timeline](docs/project-timeline.md).

## Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, shadcn/ui
- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, httpx
- **Database:** PostgreSQL 16 (Docker)
- **API:** REST with JSON, OpenAPI docs at `/api/docs`

## Run locally

### Requirements

Git, Docker, Python 3.12+ and Node.js (LTS).

### Get the code

```bash
git clone https://github.com/adissass/seat-freak.git
cd seat-freak
```

Run the remaining commands from the repository root.

For the refreshed presentation dataset, see the [fictional booking catalog](database/FICTIONAL_CATALOG.md). Import it into a fresh database; pulling the repo alone does not replace local data.

### One-command setup

With Docker Desktop running and Python 3.12+, Node.js and npm installed:

```bash
make setup
make dev
```

`make setup` checks the tools, creates/updates local `.env` defaults, generates a
JWT secret if missing or a placeholder, installs backend and frontend dependencies,
starts PostgreSQL and waits for readiness, applies every migration, and seeds an
empty database. Existing configuration, valid secrets, accounts and database data
are preserved. It never resets the database or downloads live provider data.
An existing custom JWT secret shorter than 32 characters is reported without
silently replacing it. API keys remain optional.

`make dev` applies migrations and seeds an empty database before running both
servers; Ctrl+C stops both. `make backend` initializes the database the same way.
Open http://localhost:5173. If a running API reports `relation "events" does not
exist`, run `make init-db` in another terminal, then reload the page. Initialization
preserves existing data and never resets the database.
Python defaults to `python3.12` when available, otherwise `python3`; override it
with `make setup PYTHON=python3.13` if needed. Setup can be rerun after pulling
changes. A fresh seed uses dates relative to today; rerunning setup preserves
existing seeded dates and user data.

Useful commands:

```bash
make help
make init-db          # initialize/migrate the database for an already-running app
make test-frontend     # server-free frontend tests
make test-checkout     # frontend + PostgreSQL order/concurrency tests
make browsers          # one-time Playwright Chromium installation
make test-e2e          # desktop/mobile browser tests
make stop              # stop PostgreSQL and keep its data
```

Backend tests recreate their dedicated test database (`seatfreak_test` by default).
Keep the test database separate from application data. `make setup` does not run
tests or install browser binaries; use the explicit targets above when needed.
The manual commands below remain available for individual setup steps.

### Configure

```bash
cp .env.example .env
python -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(48))" >> .env
```

The API refuses to start without a random `JWT_SECRET` of at least 32 characters; a missing, short or placeholder value such as `change-me` fails at startup with instructions. The second command generates one into your local `.env`. Never reuse a secret from the example or commit it. The defaults match the Docker database. API keys are optional: a source with no key is skipped with a warning, and the seed data makes the app usable without any keys. Keep `.env` local and never commit it.

### Start PostgreSQL

```bash
docker compose up -d db
```

This runs Postgres 16 on `localhost:5433` (user, password and database are all `seatfreak`).

### Install dependencies

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
npm --prefix frontend ci
```

### Create the schema and load demo data

```bash
backend/.venv/bin/alembic upgrade head
backend/.venv/bin/python -m backend.cli seed            # add --reset to wipe and reseed
backend/.venv/bin/python -m database.seeds.bulk --events 10000   # optional: synthetic volume data
```

The seed adds 6 users, 5 real Blacksburg/Roanoke venues with fictional events and price history, 20 real movies from a TMDB snapshot (`database/seeds/tmdb_movies.json`), and 3 local theaters with a week of showtimes. Seed prices are estimates and are labeled with source `seed`. Movie runtimes and IMDb ids are left empty until a TMDB sync fills them in.

| Demo login | Password |
|---|---|
| `demo@example.com` | `password123` |
| `admin@example.com` (admin) | `admin12345` |

### Start the app

```bash
backend/.venv/bin/uvicorn backend.main:app --reload     # API on http://127.0.0.1:8000
npm --prefix frontend run dev                          # in another terminal
```

With `VITE_DATA_MODE=api` (in `.env.example`), the frontend reads the PostgreSQL-backed
API for events, movies/showtimes, saved items, price alerts, and simulated orders.
Login and registration are available in the UI. `VITE_DATA_MODE=demo` retains the
isolated fixture-based preview; an unset mode defaults to demo. Restart Vite after
changing its environment. See [frontend/README.md](frontend/README.md) for routes,
configuration, tests, and order recovery behavior. Apply migrations through `0008` before
using the retry-safe checkout: `backend/.venv/bin/alembic upgrade head`.

The merged migration chain uses `0006` for available seller listings, `0007` for
legacy order keys, and `0008` for the booking foundation. If you already ran the
former local `0006` order-key migration, `0007` reuses those keys and restores the
availability view without resetting your data. Run `make init-db` after rebasing.

- Interactive API docs: http://127.0.0.1:8000/api/docs
- Health check: http://127.0.0.1:8000/api/health returns `{"status":"ok"}`

### Pull live data

```bash
backend/.venv/bin/python -m backend.cli sync                          # Blacksburg, 50-mile radius (covers Roanoke)
backend/.venv/bin/python -m backend.cli sync --city Richmond --state VA
backend/.venv/bin/python -m backend.cli sync --events-only --force    # ignore the cache TTL
```

An admin can also trigger a sync with `POST /api/admin/sync` and check its progress with `GET /api/admin/sync-runs`.

Freshness rules:
- Events and showtimes are re-fetched after 6 hours, TMDB "now playing" after 24 hours, and per-movie metadata after 7 days.
- Every attempt is logged in `sync_runs`.
- MovieGlu evaluation keys only return sandbox data, so `MOVIEGLU_TERRITORY` / `MOVIEGLU_GEOLOCATION` default to the sandbox values (`XX`, `-22.0;14.0`).

| Variable | Where to get it |
|---|---|
| `TICKETMASTER_API_KEY` | developer.ticketmaster.com (5,000 calls/day, 5 req/s) |
| `SEATGEEK_CLIENT_ID`, `SEATGEEK_CLIENT_SECRET` | seatgeek.com/account/develop |
| `TMDB_TOKEN` | themoviedb.org → Settings → API → "API Read Access Token" |
| `MOVIEGLU_API_KEY`, `MOVIEGLU_CLIENT`, `MOVIEGLU_AUTHORIZATION` | developer.movieglu.com |

What each provider actually returns for the demo area (prices, timezones, TBA events, sandbox limits) is in [`docs/provider-coverage.md`](docs/provider-coverage.md).

### Run the tests

```bash
backend/.venv/bin/python -m pytest                       # full suite with the 100% line + branch coverage gate
backend/.venv/bin/python -m pytest --no-cov backend/tests/test_sync.py   # a subset, skipping the gate
```

The tests need the Docker database running. They rebuild a separate `seatfreak_test` database from the migrations on every run, and each test runs inside a transaction that is rolled back. External APIs are mocked. Coverage is configured in `pyproject.toml` (`fail_under = 100`, branch coverage on).

| Suite | Covers |
|---|---|
| `backend/tests/test_*.py` | models and constraints, seed, API clients (retries, timeouts, malformed payloads), matching, sync, CLI |
| `backend/tests/api/` | every endpoint: auth, validation (422), not found (404), other users' data (404), admin-only (403) |
| `backend/tests/stress/test_edge_cases.py` | boundary and hostile input on every endpoint (ids at the bigint limit, NUL bytes, unicode, paging limits, lat/lon extremes, far dates) |
| `backend/tests/stress/test_concurrency.py` | simultaneous watchlist adds, alerts, orders, registrations, search fallbacks and syncs against a real uvicorn server |
| `backend/tests/stress/test_volume.py` | 3,000-event sync (and idempotent re-sync), search latency and index usage with 10k events |

A Locust load test for the search, cheapest and detail endpoints is in [`loadtest/`](loadtest/README.md).

### Continuous integration

`.github/workflows/ci.yml` runs on every pull request to `main`, on pushes to `main`, and on demand. It needs no secrets or provider keys: a random JWT secret is generated per run and the tests use an isolated PostgreSQL 16 service.

| Check name | What it runs |
|---|---|
| `backend (python 3.12)` | pinned `backend/requirements.txt`, `alembic upgrade head` on an empty database, then the full backend suite with the 100% coverage gate (migration, concurrency and volume tests included) |
| `backend (python 3.13)` | the same on Python 3.13 |
| `frontend (build and browser tests)` | `npm ci` from the lockfile, `npm run build`, then the Playwright tests on desktop and mobile Chromium |

When a job fails it uploads its reports as artifacts: JUnit XML and coverage for the backend, and Playwright traces and screenshots for the frontend. Those three check names are what branch protection would require. Changing branch protection is up to the repository admins.

See [the frontend API contract](docs/frontend-api-contract.md) for UI integration
decisions, response examples, and pending implementation boundaries.

## API overview

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/register`, `POST /api/auth/login` (JWT), `GET /api/auth/me` |
| Events | `GET /api/events` (q, city, state, start, end, category, max_price, sort=date\|price), `GET /api/events/{id}` (sources and price history) |
| Movies | `GET /api/movies` (q, genre), `GET /api/movies/{id}`, `GET /api/movies/{id}/showtimes` (lat/lon or zip, radius_miles, day) |
| Cheapest | `GET /api/cheapest/events/{id}`, `GET /api/cheapest/movies/{id}` |
| Watchlist | `GET`/`POST /api/watchlist`, `DELETE /api/watchlist/{id}` |
| Price alerts | `GET`/`POST /api/alerts`, `POST /api/alerts/{id}/reset`, `/pause`, `/resume`, `DELETE /api/alerts/{id}` |
| Orders | `GET`/`POST /api/orders` (optional `Idempotency-Key` header makes retries return the original order), `POST /api/orders/{id}/cancel` (before the event or showtime starts) |
| Local booking | Under `/api/booking`: public `GET /events/{id}/inventory`; authenticated `GET`/`POST /holds`, `POST /holds/release`, `GET`/`POST /orders`, `GET /orders/{id}`, `POST /orders/{id}/cancel`, `GET /tickets`, `GET /tickets/{id}` |
| Booking admin | Admin-only `/api/admin/booking`: venues, sections, seats, events, publication, theater/screening links and reports. React: `/admin/booking`. |
| Provider sync admin | `POST /api/admin/sync`, `GET /api/admin/sync-runs` |

Booking needs explicitly configured local stock; #46 adds representative demo
scenarios. Catalog records without that configuration remain discovery-only.
React API mode connects these routes; fixture demo mode remains separate. See the [booking contract](docs/booking-api-contract.md)
for holds, required confirmation idempotency keys and decimal-string amounts.

Price alerts are checked after every sync and whenever an alert is created, reset or resumed. Paused alerts are never triggered. Triggered alerts show up in `GET /api/alerts?triggered=true`.

## Database

- [`docs/schema.md`](docs/schema.md): ER diagram and design decisions (cross-source matching, append-only price history, normalization)
- [`database/schema.sql`](database/schema.sql): plain SQL export. Regenerate it with `python -m backend.cli export-schema --docker seatfreak-db`
- [`docs/queries.sql`](docs/queries.sql): showcase queries (cheapest per category, price drops, most-saved, cross-source comparison…)

## Project workflow

Work on an Issue from the GitHub Project board, assign it to yourself, and move it to **In Progress**. Start a branch from the latest `main`; do not push directly to `main`:

```bash
git switch main
git pull --ff-only
git switch -c feature/issue-4-event-search
```

Use `feature/`, `fix/`, `docs/`, or `chore/` prefixes and include the Issue number when applicable. Use commit prefixes such as `feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, and `test:`. Open a focused pull request to `main`, reference its Issue (for example, `Closes #4`), explain how it was checked, and request at least one teammate review. Move the Issue to **Done** after the change is reviewed and merged.

## Repository layout

```text
frontend/                React + TypeScript app
backend/
  main.py                FastAPI app
  api/                   Route handlers
  models/                SQLAlchemy models
  schemas/               Pydantic request/response models
  clients/               Ticketmaster, SeatGeek, TMDB, MovieGlu clients (shared throttle/retry base)
  sync/                  Sync job, cross-source matching rules
  services/              Auth, queries, price-alert evaluation
  cli.py                 sync / seed / export-schema commands
  tests/
database/migrations/     Alembic migrations
database/seeds/          Demo data script
database/schema.sql      Exported schema
docs/                    Schema documentation and showcase SQL
loadtest/                Locust load test
docker-compose.yml       Local PostgreSQL
.env.example             Configuration template
```

## Links

- [GitHub Issues](https://github.com/adissass/seat-freak/issues) · [Pull requests](https://github.com/adissass/seat-freak/pulls)
- [React](https://react.dev/) · [FastAPI](https://fastapi.tiangolo.com/) · [SQLAlchemy](https://docs.sqlalchemy.org/) · [Alembic](https://alembic.sqlalchemy.org/) · [PostgreSQL](https://www.postgresql.org/docs/)
