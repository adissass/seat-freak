# Seat Freak frontend

React + TypeScript + Vite. The Record Store Index UI runs in one of two explicit
data modes:

| `VITE_DATA_MODE` | What it does |
| ---------------- | ------------ |
| `demo` (default) | Local fictional fixtures. No network requests. |
| `api`            | Event discovery and details come from the FastAPI catalog at `VITE_API_BASE_URL`. |

Any other value shows a configuration error instead of silently picking a mode.
In API mode a failed request shows the error with a retry; it never falls back to
fixtures.

From the repository root:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
npm --prefix frontend run build
```

## Try the slice

- `/`: search, filter, and sort the demo lineup.
- `/events/hollow-pines`: compare sellers and save an event.
- `/checkout/hollow-pines?listing=hp-a`: adjust quantity and confirm a demo order.
- `/confirmation`: see the receipt after checkout.
- `/saved`: view saved events for the current session.
- `/components`: inspect shared controls, product components, and state examples.

Saved items and the latest receipt live in React memory and reset on reload.
The checkout does not take payment, reserve inventory, or save a real order.

## Component boundaries

| Directory                  | Responsibility                                                            |
| -------------------------- | ------------------------------------------------------------------------- |
| `src/components/ui/`       | Official shadcn components using Base UI; shared control styles live here |
| `src/components/events/`   | Event cards/posters, saved controls, seller selection, order summary      |
| `src/components/layout/`   | Wordmark, navigation, footer, route focus handling                        |
| `src/pages/`               | Screen composition and route-specific state                               |
| `src/data/events.ts`       | Typed demo fixtures and shared date/money formatting                      |
| `src/lib/demo-context.tsx` | Session-only saved items and simulated receipt                            |
| `src/style.css`            | Brand tokens, bundled fonts, responsive product layouts                   |

The shadcn controls are source files in this repo. Use their variants instead of
restyling each screen. Build product components by composing those controls;
the component gallery uses the same components as the browsing flow.

The integration decisions and endpoint examples are in
[the frontend API contract](../docs/frontend-api-contract.md).

## API mode

Start the seeded backend (see the root README), then in the repository `.env`:

```bash
VITE_DATA_MODE=api
VITE_API_BASE_URL=http://127.0.0.1:8000/api   # "/api" is appended if missing
```

and run `npm --prefix frontend run dev` (port 5173, which the API allows via CORS).

| Piece | Where |
| ----- | ----- |
| Mode and base URL parsing | `src/lib/config.ts` |
| Shared request helper, `ApiError`, safe id parsing | `src/lib/api.ts`: auth, movie and watchlist work should call `apiRequest` rather than `fetch` |
| Superseded requests aborted and ignored | `src/lib/use-async.ts` |
| Event wire types and mapping | `src/data/event-api.ts` |
| Shared event view, time and money rules | `src/data/catalog.ts` |

What API mode supports today:
- **Discovery:** search, category, city, date range, date/price sort and pagination (12 per page), all sent as API parameters. Search text, category and sort are in the URL; city, dates and page are not yet (#34 owns URL state).
- **Event details:** per-source offers with the API's `available` flag, labelled seed estimates, and price history.
- **Times:** each event uses its own timezone. Events without one are shown in UTC and labelled; time-TBA events show the local date and "Time TBA".

Transitional actions:
- **Saving and booking:** disabled in API mode, with an explanation.
- **`/saved`, `/checkout/…` and `/confirmation`:** show a "not connected yet" page instead of running fixture-only handlers on API ids.
- **Follow-up tickets:** saves (#30), auth (#28) and booking (#32) replace these gates.

A provider price is not local ticket stock. "No current price" never means sold out.

## Accounts (API mode)

`/register`, `/login` and `/account` use the existing auth endpoints through the
shared request layer (`src/lib/auth.tsx`), following the contract's decision:

- **Token storage:** the Bearer token is kept in `sessionStorage` under `seatfreak.accessToken`; never in `localStorage` or the URL. If storage is blocked, the session lives in memory and the sign-in form says that a reload signs out.
- **Restoring a session:** after a reload the token is verified with `GET /auth/me` before any account data is shown. A 401 clears it. A network failure keeps account data hidden and offers a retry.
- **Registering:** registration is followed by an explicit login; registering never authenticates on its own.
- **Ending a session:** sign-out is client-side clearing. The JWT `exp` schedules automatic sign-out, and any protected request that returns 401 (`useAuth().request`) also signs out. Both show "Your session expired" and keep a safe return path. Failed logins never trigger that handler.
- **Return links:** `?next=` only accepts same-app paths (not `//host`, absolute URLs, backslashes or the auth pages themselves). Signing in just returns to the page; it never creates a hold or promises a selection is still available.
- **Late responses:** a generation counter drops responses that arrive after a sign-out or a different sign-in.
- **Demo mode:** no auth requests are made, and `/login` explains that accounts need API mode.

Follow-up tickets (#30 saves, #33 alerts, #32 booking) should call `useAuth().request`
for protected endpoints so expiry handling stays in one place.

## Browser smoke tests

One-time browser installation, then run from `frontend/`:

```bash
npx playwright install chromium
npm run test:e2e
```

Tests cover the demo checkout total, seller selection, saved events, search,
filters, invalid routes, and keyboard tabs at desktop and mobile sizes.

The runner starts three Vite servers:

| Port | Mode | Used by |
| ---- | ---- | ------- |
| 4175 | demo | demo specs |
| 4176 | API mode, pointed at a placeholder host | `api-*.spec.js`, which answer every request with `page.route`, so they need no backend |
| 4177 | invalid mode | the configuration-error test |

The seeded-API smoke check (`api-smoke.spec.js`) is skipped unless you point it at a running seeded backend:

```bash
SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api npx playwright test api-smoke
``` Screenshot evidence
is written to the ignored `frontend/test-results/` directory.

For static hosting, configure a fallback to `index.html` so direct route links
work; Vite's development and preview servers already provide this behavior.
