# Issue #31 — movie catalog saves

Catalog cards now compose the existing SaveItemButton and shared account watchlist.
Accessible names identify the movie; pressed/pending/error behavior stays in the
shared control. Detail-page behavior remains unchanged. Saved-page tiles omit the
catalog save control and retain their existing single Remove saved item action.

| Evidence | Source |
|---|---|
| [Catalog card, desktop](movie-catalog-seeded-desktop.png) | Real seeded FastAPI/PostgreSQL: movie saved from the catalog, then restored on reload. |
| [Catalog card, mobile](movie-catalog-seeded-mobile.png) | The same persisted selected card at a 390px viewport. |
| [Mixed saved list](saved-events-seeded-mobile.png) | Real account contains the catalog-saved movie and an event; removing the event preserves the movie. |
| [Failed unsave](movie-catalog-unsave-error-mobile.png) | Mocked API failure retains selected state, reports the error and permits retry. |

## Verification

- **116 desktop/mobile browser tests passed**. New cases cover catalog sign-in
  return, catalog/detail/reload synchronization, mixed lists with overlapping
  event/movie numeric IDs, failed/duplicate saves, failed removal/retry, missing
  metadata, unavailable targets, 401 recovery, logout and account switching.
- **Six real seeded API smoke scenarios passed**. The shared account scenario now
  saves a movie through the catalog UI instead of a direct test API insertion,
  verifies detail selection and mixed persistence, removes only the event and
  checks that a second account sees neither bookmark.
- **26 unit tests**, demo/API production builds and whitespace checks passed.
- Desktop/mobile screenshots were inspected against the existing Barlow, cobalt
  and paper system. No CSS, tokens, dependencies, schema or backend behavior changed.

These are bookmarks, not reserved seats or owned tickets. The independent demo
keeps its existing fixture behavior. Cross-client changes still require reload
or a local mutation-triggered refresh; no polling was added. Verification uses
disposable seed data and labelled mocks, not production data or fresh provider imports.
