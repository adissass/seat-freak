# Provider access and coverage

Audit of what each configured data source actually returns for the demo area. Retrieved **2026-11-17** (21:29–21:31 UTC) with the project's own clients and `python -m backend.cli sync`, for Blacksburg, VA: the default 50-mile radius around 37.2296, −80.4139, events for the next 30 days. The run used a disposable database. No credentials appear here or in the fixtures.

## Source matrix

| Source | Access on 2026-11-17 | Events | Real ticket prices | Movie metadata | Showtimes | Notes and limits |
|---|---|---|---|---|---|---|
| Ticketmaster Discovery v2 | **Real key, working** | 22 events (one page) in Blacksburg, Roanoke and Salem | **None in this sample.** 0 of 22 events had `priceRanges` | — | — | 5,000 calls/day and 5 req/s (the client throttles to 4.5/s); 100 per page, up to 5 pages. Only 12 of 22 events carry `dates.timezone`; 4 are time TBA. |
| SeatGeek v2 | **No credentials** (`SEATGEEK_CLIENT_ID` empty): skipped, 0 requests | not available | not available (SeatGeek's `stats.lowest_price` would be the price source) | — | — | Needs a client id from seatgeek.com/account/develop. Every sync records `skipped: missing API credentials`. |
| TMDB v3 | **Real read token, working** | — | **Never** (TMDB has no ticket data) | 39 now-playing US movies, all with runtime, IMDb id, poster, overview, release date and genres | **Never** | Region `US`, 2 now-playing pages per sync plus up to 50 detail lookups for stale movies. |
| MovieGlu | **Not usable yet.** `MOVIEGLU_MODE=sandbox`, but both `MOVIEGLU_*_AUTHORIZATION` values are just `Basic` with no credential, so the client treats it as unconfigured: skipped, 0 requests, no evaluation requests spent | — | not available | — | not available | Sandbox and evaluation keys only return the sandbox territory (`XX`, geolocation −22.0;14.0), not real Blacksburg cinemas. |
| `seed` and the demo sellers | internal | fictional | **fictional estimates** | real TMDB snapshot plus one fictional movie | fictional estimates | See `database/seeds/README.md`. |

What this means for the demo:
- **Observed provider prices:** none of the 22 Ticketmaster records in this sample had `priceRanges`, so the app has no externally observed event prices. SeatGeek credentials are the only configured route to them, and they are optional.
- **Local booking is unaffected.** The reconciled milestone (#2) uses generated local seat/GA inventory, local prices and simulated payment. Ticketmaster event metadata plus local inventory is a complete demo path without SeatGeek. Local prices are demo prices, never shown as provider quotes.
- **Movie metadata** is real, but **showtimes** come only from the seed until MovieGlu has working credentials. Even then, the evaluation tier would only return sandbox data.

## Sync evidence (sanitized)

Three runs against an empty, migrated database:

| Run | Ticketmaster | SeatGeek | MovieGlu | TMDB |
|---|---|---|---|---|
| 1. `sync` | ok, 22 items | skipped (missing credentials) | skipped (missing credentials) | ok, 79 items (40 now-playing + 39 detail refreshes) |
| 2. `sync --force` | ok, 22 items | skipped | skipped | ok, 40 items |
| 3. `sync` | skipped (cache is fresh) | skipped | skipped | skipped (cache is fresh) |

After the repeat syncs:
- **Events:** 22 events, 22 `event_sources` rows, 0 duplicate `(source, external_id)` pairs.
- **Venues:** 5, all with coordinates.
- **Listings:** 0 (no prices).
- **Showtimes:** 0.
- **Movies:** 39, all complete.

## Representative cases found

- **Time TBA:** 4 events have a date but no time, for example the Virginia Tech vs. Virginia football game on 2026-11-28. They're stored at local midnight with `time_tba`, as designed.
- **Missing timezone:** 10 events have no `dates.timezone`. The start instant is still correct (Ticketmaster sends UTC `dateTime`), and local-day logic falls back to America/New_York.
- **One game listed twice by Ticketmaster:** "Virginia Tech Hokies Womens Basketball vs. Campbell Fighting Camels" on 2026-12-13 appears as `Z7r9jZ1AA7KO4` (17:00) and as `Z7r9jZ1AAev88` (time TBA). Because a source never merges its own records, the app shows two events. Whether to collapse a same-source TBA placeholder into its timed twin is an open decision. It's recorded here, not changed.
- **Performing Arts Theatre as its own venue:** Ticketmaster names Berglund's theatre "Berglund Performing Arts Theatre", with coordinates about 0.5 km from the arena. That supports keeping the halls separate (case V06 in [matching-benchmark.md](matching-benchmark.md)).
- **Geocoding offsets:** Ticketmaster puts Cassell Coliseum about 0.8 km and Lane Stadium about 4 km from their real locations. The identical-name rule merges them with the seed venues.

## Fixtures

`backend/tests/fixtures/providers/` holds sanitized samples from this run: 5 Ticketmaster events (timed, time TBA, missing timezone, and the Campbell pair) and 3 TMDB now-playing results plus one movie detail.
- **Trimmed:** they keep only the fields our parsers read. Links and query strings are removed, and there are no tokens or personal data.
- **Tests:** `backend/tests/test_provider_samples.py` runs the production parsers on them offline. The normal test suite never calls a provider.

## Reproduce

```bash
createdb -h localhost -p 5433 -U seatfreak provider_audit        # or psql ... -c "CREATE DATABASE provider_audit"
export DATABASE_URL=postgresql+psycopg://seatfreak:seatfreak@localhost:5433/provider_audit   # SQLAlchemy URL for Alembic and the CLI
backend/.venv/bin/alembic upgrade head
backend/.venv/bin/python -m backend.cli sync            # reads keys from .env / backend/.env
backend/.venv/bin/python -m backend.cli sync --force    # repeat: counts must not change
psql postgresql://seatfreak:seatfreak@localhost:5433/provider_audit -c "SELECT source_code, status, items_upserted, message FROM sync_runs ORDER BY id"
```

**Fallbacks:**
- A source without credentials is skipped with a warning and recorded in `sync_runs`; it never fails the sync.
- With no keys at all, `python -m backend.cli seed` gives a complete demo with labelled estimates.
- To enable MovieGlu, put the full `Basic <base64>` value from the MovieGlu portal into `MOVIEGLU_SANDBOX_AUTHORIZATION` (or `_EVAL_`) and keep `MOVIEGLU_MODE=sandbox` until evaluation requests are approved.
- Estimated movie prices stay estimates even when MovieGlu supplies real showtimes.
