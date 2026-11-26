# Issue #29 — movie filter acceptance

Movie discovery was already integrated. This change finishes URL validation and
recovery using the existing API client, catalog page and request-state components.

| Capture | Source and behavior |
|---|---|
| [Filtered showtimes](movie-seeded-filtered-showtimes.png) | Real FastAPI/PostgreSQL response from the committed seed, filtered by a known ZIP, a day with stored showings and a 200-mile radius. |
| [Unknown location](movie-seeded-unknown-location.png) | Real backend rejects syntactically valid but unknown ZIP 00000; the page shows the error rather than fixture results. |
| [Mobile filters](movie-filtered-showtimes-api-mobile.png) | Mocked API browser fixture verifies normalized URL/control/request agreement, reload and Back/Forward. Fixture showings do not simulate server-side filtering. |
| [Mobile invalid URL](movie-invalid-url-api-mobile.png) | An unsupported direct-URL parameter blocks showtime requests and offers a clear-filters recovery action. |

## Validation

- 26 client unit tests passed, including ZIP/ZIP+4, defaults, leap/calendar dates,
  finite decimal radius bounds, duplicate and unsupported query parameters.
- 98 offline desktop/mobile browser tests passed. New cases cover malformed direct
  URLs making no showtime request, canonical links without duplicate requests,
  control restoration, unknown locations, server date limits, empty results and
  failed-request retry.
- All five real seeded API smoke scenarios passed. The final expanded movie case
  was rerun successfully using an actual stored showing's day, with a nonempty
  filtered response and matching rendered row count. Smoke teardown waits for
  pending route forwarding before disposing the browser request context.
- Production builds passed in demo and API modes; whitespace checks passed.

The backend and schema are unchanged. Screenshots use a disposable PostgreSQL 17
database plus labelled browser fixtures; live provider imports and production
data were not retested. The server remains authoritative for known ZIP locations
and its configured timezone/date window. Movie catalog Save controls and event
discovery URL state remain separate tickets #31 and #34.
