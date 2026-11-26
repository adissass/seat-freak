# Issue #30 — saved-event acceptance

The existing shared watchlist already persists event and movie bookmarks. This
change adds event-specific acceptance coverage and one production line: refresh
the Saved page's authoritative list after a failed removal.

## Reproduced defect

An event bookmark removed by another tab/client left a stale card in this tab.
Clicking Remove returned 404 but never refreshed the list. The new regression
failed on desktop and mobile before the fix; it now reaches the correct empty
state while retaining the error. A failed 503 removal retains the server's item
and allows retry rather than claiming success.

## Evidence

| Capture | Source |
|---|---|
| [Saved events and movies, desktop](saved-events-seeded-desktop.png) | Real FastAPI/PostgreSQL, committed seed, newly registered account and persisted bookmarks restored on reload. |
| [Saved events and movies, mobile](saved-events-seeded-mobile.png) | The same real persisted mixed list at a 390px viewport. |
| [Failed unsave, desktop](saved-event-failed-unsave-api-desktop.png) | Mocked failure leaves Unsave selected, reports the error and allows retry. |
| [Failed unsave, mobile](saved-event-failed-unsave-api-mobile.png) | The same focused recovery state on the mobile browser project. |

## Checks

- **110 desktop/mobile browser tests passed**, including six new event-specific
  scenarios in both projects: signed-out return to the event, save/unsave/reload,
  duplicate recovery, failed mutation retry, concurrently removed bookmarks,
  deleted targets, expired sessions, account switching and logout during a save.
- Mixed-list tests deliberately give an event and movie the **same numeric
  target ID**, with distinct bookmark IDs, and verify that removing the event
  preserves the movie. The mock now mirrors backend duplicate/per-record removal
  behavior instead of deleting the whole fixture list.
- **Six real seeded API smoke scenarios passed**. The new case saves an event
  through sign-in, reloads its selected state, restores a mixed server list,
  removes only the event and verifies a second account cannot see the first
  account's bookmarks.
- **26 unit tests**, API/demo production builds and whitespace checks passed.

Backend, schema, dependencies, design and demo behavior are unchanged. This is
bookmark coverage, not ticket ownership/holding. Cross-client changes require a
reload or a local mutation-triggered refresh; no polling was added. Tests use
disposable seeded data and labelled mocks, not production data or fresh provider
imports. Movie catalog save controls remain #31.
