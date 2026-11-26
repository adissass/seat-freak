# Issue #49 — working administration

Captured from React API mode against an isolated PostgreSQL 17 database, migrated
and loaded with the committed seed, then configured through the admin UI. No
production database or live provider calls were used. Date/IDs vary between runs.

| Evidence | What it demonstrates |
|---|---|
| [Assigned layout](01-admin-assigned-layout-desktop.png) | Admin-created section and row/seat labels; two assigned seats for a bounded test layout. |
| [Published inventory](02-admin-published-inventory-desktop.png) | Assigned and GA allocations, stored prices, publication and customer-flow link. |
| [Customer inventory](03-admin-created-customer-inventory-desktop.png) | The new admin configuration renders real database-backed seat availability. |
| [Movie screening](04-admin-linked-screening-desktop.png) | Seed screening linked to an admin-created movie event, then published through the shared inventory model. |
| [Desktop reports](05-admin-reports-desktop.png) | Persisted primary/resale order counts and amounts, failed activity and a real simulated cancellation. |
| [Mobile reports](06-admin-reports-mobile.png) | Responsive navigation/forms and a keyboard-focusable, horizontally scrollable report table. |

## Checks

- Backend: **867 passed, 100% line and branch coverage**. Includes every admin
  endpoint's permission boundary, draft edits/constraints, immutable issued stock,
  preserved held quote/history, movie publication, date boundaries and recorded
  sales/resale totals. Four concurrent publish requests produce exactly one
  two-assigned/two-GA stock set.
- Frontend: **25 unit tests; 92 desktop/mobile browser tests passed**.
- Real seeded browser smoke: **5 passed**, including admin setup/publication,
  customer inventory, screening linkage, cancellation reporting and regular-user
  report denial. Tests create/consume only disposable local stock.
- Demo/API production builds, Ruff and whitespace checks passed.

The final visual check preserved the approved Barlow/cobalt/paper system and
existing shared components. No design tokens or global component behavior changed.
Layouts are intentionally small fixtures, not real provider seat maps. Reports
use current order status within an order-creation window, not historical status
snapshots or commercial revenue. See [admin workflow and limits](../../booking-administration.md).
