# Project timeline

Key decisions and handoff context for Seat Freak, the CS4604 database project.
Entries describe the state at that checkpoint; consult the [README](../README.md)
for current setup, [PRODUCT.md](../PRODUCT.md) for product scope, and
[DESIGN.md](../DESIGN.md) for visual rules.

## November 5, 2026 — Initial application setup

- Scaffolded React, TypeScript, Vite, and Tailwind, with a Flask/SQLAlchemy
  backend and PostgreSQL configuration.
- Flask was the initial choice because it was demonstrated in class and gave
  the team a familiar starting point.
- Local frontend, API health, and a database query were checked during setup.
  A successful health response alone does not verify database connectivity.
- Setup merged through [PR #4](https://github.com/adissass/seat-freak/pull/4)
  (`8e85872`; merge `03dd8d8`).

## November 10, 2026 — Movie demo data

- Nate added a movie snapshot with fictional runtimes and showtimes
  (`4f5a795`).
- That demo targets a separate `movie_demo` database and schema. It is not
  interchangeable with the later application seed.

## November 15, 2026 — Full backend merged

- Awab's [PR #5](https://github.com/adissass/seat-freak/pull/5) replaced the
  Flask starter with FastAPI, SQLAlchemy, Alembic, and PostgreSQL (`2728612`).
- Added database models/migrations, demo seed data, external API clients,
  sync jobs, authentication, catalog endpoints, saved items, alerts, and
  simulated orders, with a backend test suite.
- The newer application seed covers users, events, prices, movies, theaters,
  and showtimes. Use it for eventual frontend integration.
- The old `backend-setup` branch contains the work squash-merged into `main`.
  Start follow-up fixes from current `main` to avoid confusing ancestry.

## November 15, 2026 — Product and visual direction selected

- Audience: anyone comparing ticket prices, rather than only students or
  people around Blacksburg. Local fixtures are examples, not a market limit.
- First user flow: discover an event → compare sellers → simulated checkout.
  The app does not process real payments or reserve real tickets.
- Approved **Record Store Index**: cobalt blue, orange, pale neutral surfaces,
  Barlow Condensed Bold headings/wordmark, and Barlow Regular interface text.
- Built the [HTML brand toolkit](design/brand-toolkit.html) directly in code.
  It remains the original visual reference; React is the maintained UI.
- Kept the 1440px maximum content width after reviewing it on a wide display.

## November 15, 2026 — React baseline and reusable components

- Translated the approved direction into React with shadcn/Base UI controls.
  Product components compose those controls: event cards/posters, save buttons,
  seller selection, and order summaries.
- Completed a local discover → compare → checkout → receipt slice, plus
  search, category filters, sorting, saved events, and `/components`.
- Used fictional fixtures while the backend was under review. There are no
  API calls; saved items and the latest receipt live in React memory and reset
  on reload. Price calculations use integer cents.
- Refined seller selection into padded, rounded rows; stabilized navigation
  across routes; anchored the footer on short pages.
- Validation: clean dependency install, production build, and eight browser
  tests passed across desktop/mobile, including a 2560×1440 layout check.
  See [frontend/README.md](../frontend/README.md) for routes and commands.

## November 15, 2026 — PR preparation

- Prepared the frontend on `feature/frontend-baseline`. At this checkpoint,
  changes were uncommitted and no frontend PR had been opened.
- Consolidated the fonts and license, updated documentation, ignored local
  design-tool/test artifacts, and removed the tracked TypeScript build cache.
- Production dependency audit was clean. Six transitive advisories remained
  in the shadcn CLI's development dependencies; no forced downgrade was made.
- Backend code and database schema were left unchanged by the frontend work.

## November 15, 2026 — Backend direction and assigned fixes

The current direction is to keep FastAPI and fix the existing implementation,
rather than revert the entire backend PR. Its validation and API documentation
fit the JSON API, while a Flask migration would add work without fixing the
identified logic issues. Coordinate this direction with Awab before parallel
backend work; course framework requirements have not been independently checked.

Created the following issues, assigned to **AwabEltigani**, labeled `bug`, and
added to **Seat Freak Development → Todo**:

| Priority | Issue | Expected result |
|---|---|---|
| High | [#6 Reject missing/default JWT secrets](https://github.com/adissass/seat-freak/issues/6) | Explicit valid configuration; clear startup failure for placeholders. |
| High | [#7 Block unavailable seller listings](https://github.com/adissass/seat-freak/issues/7) | Old price snapshots cannot authorize unavailable tickets. |
| Medium | [#8 Reconcile reinstated event status](https://github.com/adissass/seat-freak/issues/8) | Reinstatement and conflicting providers follow a deterministic policy. |
| Medium | [#9 Fix sync freshness identity](https://github.com/adissass/seat-freak/issues/9) | Changed coordinates/radius cannot incorrectly reuse a prior sync. |

These came from code review, not an independently rerun full backend suite.
Each ticket includes reproduction steps and regression-test acceptance criteria;
reproduce the behavior before applying a fix.

## November 15, 2026 — Frontend baseline published

- Committed the frontend baseline as `402a9c8` and pushed
  `feature/frontend-baseline`.
- Opened [PR #11](https://github.com/adissass/seat-freak/pull/11) targeting `main`.
  It includes the reusable components, mock event flow, browser tests, and
  project/design documentation.
- The foundation is now available on GitHub. The movie frontend milestone is
  [#10](https://github.com/adissass/seat-freak/issues/10); start from the merged
  baseline or explicitly base its branch on the published frontend commits.

## Next handoff

- Review and merge the frontend baseline in PR #11.
- Complete the focused backend fixes and verify them against PostgreSQL.
- Agree on API response shapes and connect the frontend to the application seed.
- Resolve authentication, live availability, and persisted order/saved-item
  behavior during integration. Check the implementation against the submitted
  milestone design tracked in [#2](https://github.com/adissass/seat-freak/issues/2).
- Update this timeline when a decision changes or a milestone is completed;
  keep detailed setup and design rules in their linked source documents.
