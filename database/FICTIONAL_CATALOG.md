# Fictional booking catalog

`fictional-catalog.sql` is a complete schema and sanitized catalog snapshot from
December 3, 2026: 38 events, 21 linked movie screenings, 3,324 available tickets,
and 59 price observations. Thirty-seven events/screenings have bookable stock;
the remaining custom event is a draft. Prices are fictional USD asking prices,
not verified market prices. Movie metadata retains the existing TMDB seed data;
local screening times, venue layouts and inventory are fictional.

The snapshot includes the six public seed accounts, with freshly generated
password hashes. It contains no customer accounts, bookings, payments, holds,
saved items, alerts or resale activity. Shared logins:

| Role | Email | Password |
| --- | --- | --- |
| Customer | demo@example.com | password123 |
| Admin | admin@example.com | admin12345 |

These are public development credentials; do not use this snapshot for a public
production deployment.

## Load into a fresh database

Pulling the repository does not update an existing database. Keep your current
database intact and import into a **new, empty database**. The snapshot includes
the schema and Alembic revision, so do not run migrations before importing it.
The import stops on errors and runs as one transaction.

From the repository root, with native PostgreSQL running:

```bash
createdb -h localhost -p 5432 seatfreak_catalog
psql -h localhost -p 5432 -d seatfreak_catalog -X -v ON_ERROR_STOP=1 -1 -f database/fictional-catalog.sql
```

For the repository's Docker database instead:

```bash
docker compose up -d db
docker compose exec -T db createdb -U seatfreak seatfreak_catalog
docker compose exec -T db psql -U seatfreak -d seatfreak_catalog -X -v ON_ERROR_STOP=1 -1 < database/fictional-catalog.sql
```

Update `DATABASE_URL` in your local `.env` to use `seatfreak_catalog`, retaining
your own PostgreSQL username, password and port (native usually 5432; Docker
5433). Keep `TEST_DATABASE_URL` pointed at a separate test database. Restart the
API after changing the URL, then use `make dev` as usual. Do not reset/reseed the
imported database: that replaces this catalog with the standard seed fixtures.

Dates are fixed to the December 2026 snapshot, so events eventually become past
events and disappear from upcoming searches. This is a presentation dataset,
not a replacement for the normal date-relative seed command. The SQL was
restore-tested on PostgreSQL 17; the project Docker image uses PostgreSQL 16.
