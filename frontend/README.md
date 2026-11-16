# Seat Freak frontend

React + TypeScript + Vite. The Record Store Index UI currently uses local,
fictional fixtures and makes no backend requests.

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

The proposed integration decisions and endpoint examples are in
[the frontend API contract](../docs/frontend-api-contract.md).

Backend integration is deliberately pending. When the contract is stable,
replace the fixture reads with an API layer that maps responses to the UI
types; confirm pricing, authentication, availability, and order behavior then.

## Browser smoke tests

One-time browser installation, then run from `frontend/`:

```bash
npx playwright install chromium
npm run test:e2e
```

Tests cover the demo checkout total, seller selection, saved events, search,
filters, invalid routes, and keyboard tabs at desktop and mobile sizes.
The test runner starts a local Vite server on port 4175. Screenshot evidence
is written to the ignored `frontend/test-results/` directory.

For static hosting, configure a fallback to `index.html` so direct route links
work; Vite's development and preview servers already provide this behavior.
