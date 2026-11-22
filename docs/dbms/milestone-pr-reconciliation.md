# Milestone and pending-PR reconciliation

**Date:** November 21, 2026.
**Purpose:** Preserve the review of PRs #36–43 against the submitted booking
milestone. The findings and test results below describe the original pinned
review; the recorded outcome reflects subsequent merges and public comments.
**Baseline:** `main` at `e52f12af2fe63030d670d9d7b3b1b33e1caa57c1`.

## Recorded outcome

This is the original review snapshot, not a list of still-pending merge actions.
PRs #36–41 were accepted and are now on main as six linear commits attributed
to their original author: #36 `b390cde`, #38 `814ab49`, #37 `22551bf`, #39
`47428fb`, #40 `e4c7b74`, #41 `0ea9866`. The rewritten history preserves the
same final tree as the earlier merge history. #42/#43 remain open; the confirmed
findings were posted in [#42's review](https://github.com/adissass/seat-freak/pull/42#pullrequestreview-6008813872)
and [#43's review](https://github.com/adissass/seat-freak/pull/43#pullrequestreview-6008814064),
tagging their author. The [booking plan](booking-implementation-plan.md)
is the next implementation handoff. Current-main backend CI is failing; see the
reconciliation checkpoint rather than treating historical local tests as green CI.

## 1. Decision summary

The provided milestone is a **booking and owned-ticket system**, not primarily
a seller-comparison product. It includes assigned seats, GA inventory, holds,
simulated payments, order items, resale and administration. It explicitly
allows generated local inventory and showtimes; real provider prices are not
a prerequisite for demonstrating booking.

The pending PRs mostly improve reusable catalog, data or infrastructure work.
They do not require reverting the repository, and accepting them does not have
to ratify comparison-only scope. They also do not complete the missing booking
model. Six PRs can be accepted within their reviewed scope; two need small
changes before merge.

| PR | Recommendation | Relationship to #2 |
|---|---|---|
| [#36 TBA test fix](https://github.com/adissass/seat-freak/pull/36) | **Accept first** | Corrects test fixtures to local midnight; no inventory or product-policy change. |
| [#37 Seller availability](https://github.com/adissass/seat-freak/pull/37) | **Accept as catalog correctness** | Unifies eligibility of stored seller offers. This view is not seat availability and must not become the only booking check. |
| [#38 CI](https://github.com/adissass/seat-freak/pull/38) | **Accept early** | Reusable PostgreSQL/backend/frontend validation. Does not impose a comparison product model. |
| [#39 Order idempotency](https://github.com/adissass/seat-freak/pull/39) | **Accept as transitional hardening** | Prevents duplicate snapshot orders on retries. Preserve the guarantee in the later ticket/hold transaction; do not treat this as double-booking prevention or final booking completion. |
| [#40 Demo scenarios](https://github.com/adissass/seat-freak/pull/40) | **Accept as current seed foundation** | Generated scenarios are consistent with milestone policy. Add seat/GA/hold/payment/resale fixtures in the booking phase; existing orders do not own seats. |
| [#41 Matching benchmark](https://github.com/adissass/seat-freak/pull/41) | **Accept** | Improves imported catalog identities and separates early/late performances; useful before attaching inventory. Does not supply an inventory model. |
| [#42 Provider audit](https://github.com/adissass/seat-freak/pull/42) | **Request small documentation changes** | Keep measured access evidence; fix the SQL connection example and clarify that missing provider prices/showtimes do not prevent generated local booking data. |
| [#43 Movie fixtures UI](https://github.com/adissass/seat-freak/pull/43) | **Request small filter fix** | Movie discovery/showtimes are reusable partial UI. Fix invalid-radius URL handling; booking, seat choice and ticket ownership remain required follow-ups. |

## 2. Primary milestone evidence

Source: [DB Conceptual, Logical, and UI Designent-3.pdf](<../../../DB Conceptual, Logical, and UI Designent-3.pdf>),
8 pages, in the workspace parent directory. SHA-256:
`8a5201a674df862b9825a63325b74ca7d8ba19bdc5035a3c4dc5487664c2bbd4`.
Text from all pages was read; the embedded ERD and customer/admin screen
boards were rendered and inspected. This is the supplied proposed design,
not evidence that an instructor approved later deviations.

| Pages | What the supplied design specifies | Consequence for reconciliation |
|---|---|---|
| 1–2 | User roles; venues; movie/concert/sports events; per-user event ticket limit and resale enablement; assigned/GA sections and physical seats | Current account/catalog data is useful, but section/seat inventory and event policy fields are absent. |
| 3 | Event_Section pricing; Ticket ownership, status, seat/event uniqueness and section consistency; Order and ticket-associated Order_Item | A seller snapshot plus quantity is not an equivalent purchase model. |
| 4–5 | One simulated Payment per order, owner-created Resale records, Reserve_Seat with expiry and at most one active hold per ticket | Payment, resale and holds are explicit design components. Do not silently categorize them as optional/stretch work. |
| 5 | Double-booking prevention using PostgreSQL locking and constraints | Different users buying the same ticket needs a different guarantee from replaying the same HTTP request. |
| 6–7 | Assigned seats, GA, checkout timer, expiry/payment-failure recovery, My Tickets, resale, event/layout administration and reports | Existing movie/event pages are incomplete building blocks, not the proposed full transaction UI. |
| 8 | Ticketmaster/TMDB feed catalog; locally generated seats, showtimes, transactions, ownership, resale and payments; mocked Payment allowed | SeatGeek/MovieGlu access is not a dependency of locally simulated booking. No real money, provider stock or admission tickets need be claimed. |

The [updated schema audit](schema-reconciliation.md) now maps the actual
document, including previously unrecorded max_tickets_per_user, resale_enabled,
required venue fields, payment lifecycle and admin screens. It no longer says
the original milestone is unavailable.

## 3. Review scope and pinned worktrees

All PRs currently target `main`. Detached worktrees were created alongside the
repo as `seat-freak-review-pr36` through `seat-freak-review-pr43`. The user's
audit branch and uncommitted report were preserved.

| PR | Pinned head | Own changes reviewed after |
|---|---|---|
| 36 | `ebe2568e51c90ca4ed4d37732dcf957637aad3ad` | Baseline `e52f12a` |
| 37 | `51c367a688f0ef7004eb46d1764175b9853fae75` | #36 (`ebe2568`) |
| 38 | `d1a5ebb9e95d58a75f37c37160c4f5fc0ec1fce5` | #36 (`ebe2568`) |
| 39 | `550fd06238246ed376dd60205a8b193009d6ff3f` | #37 (`51c367a`), which includes #36 |
| 40 | `8b8d7bf2cd` | #36 (`ebe2568`) |
| 41 | `1129e80b68` | #36 (`ebe2568`) |
| 42 | `27c3163d17d866b389c07f7aaa1d5c142659dd5c` | #36 (`ebe2568`) |
| 43 | `c2ba09b872c096322d2b7d5588f9280a77865b25` | Baseline `e52f12a` |

Inherited commits were reviewed once, not reported as new defects in every PR.
The comparison used `git diff e52f12a...HEAD` plus each PR's own-commit diff,
originating issues, documented standards and the supplied milestone. Standards
and specification reviews were conducted separately.

## 4. Standards / correctness

### S1 — #43: URL radius disagrees with the displayed filter (P2)

At `frontend/src/pages/movie-page.tsx:117`, `Number(params.get("radius")) ||
DEFAULT_RADIUS` accepts unsupported values such as -1 or 100. The native select
only offers 5/10/25/50. Its displayed selection falls back to 5 while the data
query still uses the unsupported value.

Confirmed in installed Chrome against the isolated combined review app:

| URL value | Displayed Distance | Actual query/result |
|---|---|---|
| `radius=-1` | Within 5 miles | No showtimes within -1 miles of Blacksburg |
| `radius=100` | Within 5 miles | Results filtered using 100 miles |
| `radius=25` | Within 25 miles | Matching 25-mile behavior |

**Requested change:** validate radius against RADIUS_OPTIONS, use the agreed
default (25) for unsupported values, and normalize the URL if appropriate.
Add a browser regression covering negative, unsupported and malformed radii
and matching filter/results state. No backend change is needed.

### S2 — #42: reproduction uses a SQLAlchemy URI with psql (P3)

`docs/provider-coverage.md:54` exports a `postgresql+psycopg://` DATABASE_URL;
line 58 passes it to `psql`. That driver-qualified scheme is for SQLAlchemy,
not libpq. The documented reproduction does not address the intended database.

**Requested change:** use a separate `postgresql://` connection URI or explicit
`psql -h/-p/-U/-d` flags. Keep the SQLAlchemy URL for backend commands.

No other confirmed correctness/security/migration defect was found in the
reviewed own changes. Potential style smells did not justify extra refactoring.
The eight original PR worktrees remain unmodified.

## 5. Spec / milestone alignment

### P1 — #42: distinguish provider quotes from local booking prices

The provider report says events have no price until SeatGeek access is added
and movie showtimes depend on MovieGlu. Its measured source limitations are
useful, but the demo implications omit the milestone's explicit local-data
policy. The successful source audit does not require changing project scope.

**Requested change:** say “no provider price returned in this sample” and
acknowledge locally generated Event_Section/Ticket pricing and generated
showtimes/inventory as the booking fallback. Do not generalize 0/22 observed
Ticketmaster prices into a claim that Ticketmaster never returns price ranges.
Provider observations remain author-reported; this review made no live calls.

### P2 — #39: retry safety is reusable, current orders remain transitional

The implementation meets #22's current per-user key, same-request replay,
payload-conflict, legacy-request and concurrency contract. It still creates
listing/quantity orders, whereas the milestone requires individual Ticket/
Order_Item/Payment/Reserve_Seat behavior. That is a broader existing #2 gap,
not a defect that #39 claims to solve.

**Reconciliation condition:** accepting #39 must not close the booking gap or
freeze its request fingerprint/response as the final ticket-purchase contract.
Later confirmation must cover selected tickets/hold identity and simulated
payment outcome atomically while retaining idempotency. Explicitly plan the
handling of legacy snapshot orders rather than assigning them invented seats.

The other PRs fit their narrow originating tickets. #37 improves catalog offer
eligibility, #40 builds on permitted generated data, and #43 is deliberately
a fixture-only discovery slice. None should be rejected solely for not
implementing inventory in that narrow PR. Conversely, merging them does not
approve removing the milestone's booking, payment, resale or admin flows.

## 6. Integration and test evidence

A separate detached `seat-freak-review-combined-20261121` worktree started at
#39 (already containing #36/#37), then merged #38, #40, #41, #42 and #43 locally.
All merged without conflicts. Synthetic local head:
`37d1833df575db05e798d7f7a98a170796d3bc36`. These local integration commits
were not pushed and do not modify author branches.

| Check | Observed result |
|---|---|
| Combined backend full pytest/coverage run | **701 passed in 97.80 s; 100% line and branch coverage** |
| Combined frontend locked install and production build | Passed |
| Combined frontend desktop/mobile Playwright suite | **20 passed in 20.6 s**, using installed Chrome |
| Extra URL-radius probe | Reproduced S1; existing passing browser tests do not cover this case |
| Separate #41 matching unit tests | 51 passed (standards reviewer) |
| Separate #42 offline parser subset | 3 passed, 1 database-dependent test deselected (standards reviewer) |
| #38 GitHub check inspection | Three successful checks: Python 3.12, Python 3.13 and frontend; [run](https://github.com/adissass/seat-freak/actions/runs/44177490614) |

The combined backend run used Python 3.12.1 and PostgreSQL 17.4 on the existing
audit-only private-socket cluster, a separate `seatfreak_pr_review_test` DB,
and disabled .env loading. Existing migration tests exercised the combined
0006/0007 chain. Project configuration/CI targets PostgreSQL 16; the inspected
#38 run is evidence for that PR, not a PostgreSQL 16 run of the synthetic tree.

No shared development database was reset. No live provider calls or keys were
used. Results apply to the pinned heads and combined tree; this was not eight
independent full-suite executions or proof of the absent booking invariants.
Local raw logs/screenshots are in `/private/tmp/seatfreak-pending-prs-*` and
`/private/tmp/seatfreak-pr43-radius-mismatch.png`; those are temporary artifacts.

## 7. Merge sequence and #2 reconciliation actions

1. Merge #36, then #38 early so subsequent PRs can benefit from CI.
2. Merge #37 before #39: #39 includes #37 and migration 0007 depends on 0006.
3. #40 and #41 can land after their shared #36 prerequisite is reconciled.
4. Request the small S2/P1 changes on #42 and S1/regression test on #43, then
   review their new heads before merging them.
5. Keep final PR targets as `main`. When shared parent commits are squash
   merged, have authors rebase remaining branches and rerun checks to remove
   inherited diffs. Do not merge a child only into an already-landed parent
   branch and assume it reached `main`.

No pending PR edits `docs/dbms/`, so there is no file-level conflict with the
current #2 reports. Broader schema/product reconciliation is still required:

- Treat the supplied PDF as the proposed design baseline and record explicit
  dispositions for deviations. Update the working PRD/product statement so
  seller comparison stops defining the primary purchase journey.
- Specify assigned-seat and GA inventory, event limits/resale policy, ticket
  ownership, persisted holds/expiry and simulated Payment lifecycle. These are
  named in the milestone; reductions need a recorded decision.
- Amend the API contract and #32's intended checkout to select local tickets,
  create/confirm holds, record simulated payment and produce owned-ticket
  results. Keep #39's retry guarantee during that transition.
- Extend #25's seed scope with assigned/GA layouts, owned tickets, hold expiry,
  failed payments, resale and competing buyers. Keep existing catalog data.
- Plan My Tickets/resale/admin screens and appropriate tests as explicit
  dependent slices. A movie catalog alone does not finish movie booking.
- Keep backend transactions short; a durable checkout hold is a database
  record/lifecycle, not a database transaction held open through human think
  time. Define row-lock ordering and expiry handling in the implementation plan.

These recommendations now have a documented handoff in the booking plan and
published implementation issues #45–50; #32 was rewritten for booking UI.
Those tickets authorize scoped follow-up work, not schema changes in this
documentation PR. Review #2's gap dispositions and proposed lifecycle defaults
before implementation. The PDF supports a locally simulated booking system;
it does not require real payment or provider inventory.

**Review summary:** Standards/correctness: 2 confirmed findings (S1 is the
largest user-visible defect). Spec: 1 documentation-policy mismatch (P1) and
1 explicitly transitional scope condition (P2), with the overall booking gap
remaining in #2. Passing tests do not turn the current comparison model into
the milestone's ticket-booking model.
