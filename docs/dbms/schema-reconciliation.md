# Schema reconciliation — Issue #2

**Status:** Reconciliation and implementation handoff complete for review; implementation and team sign-off remain separate.
**Audit date:** November 21, 2026.
**Implementation inspected and tested:** `e52f12af2fe63030d670d9d7b3b1b33e1caa57c1` (`main`, PR #35).
**Migration head:** `0005`.

## 1. Conclusion and authority

The implemented database supports catalog aggregation, stored price comparison,
accounts, watchlists, alerts, and simulated orders. It does **not** implement
seat selection, event-specific ticket inventory, exclusive reservations, or
ticket ownership. A seller price snapshot is not a seat or a stock quantity.

The submitted milestone is now available and has been reviewed: all twelve
relations, their listed attributes/constraints, the ERD, customer/admin UI and
data-source policy. It confirms assigned seating, GA, holds, simulated payments,
owned tickets and resale. The user independently confirmed seat selection as
core. Comparison-only checkout is not an equivalent implementation.

The [booking implementation plan](booking-implementation-plan.md) is the final
proposed handoff. Keep useful catalog/infrastructure work and add the missing
booking model incrementally. #2 includes no schema or application implementation.
No instructor approval of deviations has been inferred; the rubric itself was
not supplied. [PRD.md](../../PRD.md) now distinguishes target scope from current code.

**Current-main checkpoint:** `0ea98668601bd15bc7dc437f4e7c64a280d16e97`,
Alembic `0007`. PRs #36–41 have landed. The executed baseline validation below
remains explicitly tied to `e52f12a`/`0005`, not relabelled as a fresh main run.
The added eligibility view and legacy-order idempotency do not fill booking gaps.

### Source inventory

| Source | Available evidence and authority |
|---|---|
| [Submitted milestone](../reference/conceptual-logical-ui-design.pdf) | Eight pages: ERD and twelve relations (pp. 1–5), customer/admin UI (pp. 6–7), data-source policy (p. 8). Rubric/instructor deviation approval not supplied. |
| User's recent project clarification | Seat selection is intended core behavior; comparison-only checkout is insufficient. Product direction, not instructor approval. |
| User-supplied implementation plan for #2 | Authorizes this audit/report and isolated validation; excludes schema changes and new implementation features. |
| User-supplied final submission checklist | Screens/descriptions PDF and write-up PDF covering DBMS, datasets/sources, links/APIs, presentation slides, sample-user feedback, evaluation, retrospection, and recommendations. Does not establish every original schema requirement. |
| [PRD.md](../../PRD.md) and [booking plan](booking-implementation-plan.md) | Current scope and proposed implementation handoff. The parent-directory `SEAT_FREAK_PRD.md` is an older comparison-oriented working plan, superseded for direction. |
| [PRODUCT.md](../../PRODUCT.md), [project timeline](../project-timeline.md), [frontend API contract](../frontend-api-contract.md) | Explain the current direction and history; they cannot independently approve the removal of submitted requirements. Some historical entries describe earlier checkpoints. |
| [Schema documentation](../schema.md), [migrations](../../database/migrations/versions/), [SQL export](../../database/schema.sql), [models](../../backend/models/) | Evidence of implemented structure and documented intent. Runtime checks below distinguish these. |
| [Tests](../../backend/tests/), [showcase SQL](../queries.sql) | Existing integrity, query, migration, and concurrency evidence. Only the explicitly listed subset was executed in this audit. |

### Evidence labels

- **Verified:** observed directly in code/catalogs or executed in this audit.
- **Confirmed product direction:** explicitly stated by the user.
- **Submitted requirement:** directly present in the supplied milestone PDF.
- **Proposed:** a recommendation requiring review, not an accepted requirement.

## 2. Implemented database inventory

The validated `0005` baseline creates 21 application tables and one view.
`alembic_version` is additional migration bookkeeping, excluded from this count.
Current head `0007` adds the `available_listings` eligibility view and legacy
order idempotency; it does not add booking inventory tables.

| Group | Tables / view | Implemented relationships |
|---|---|---|
| Accounts and source reference | `users`, `sources` | Users own saved items, alerts, and orders; source codes identify provider/internal records. |
| Event catalog | `categories`, `venues`, `events`, `performers`, `event_performers` | Category hierarchy; event to venue is many-to-one; events and performers are many-to-many. |
| Event source identities | `venue_sources`, `event_sources`, `performer_sources` | Multiple source identities can point to one canonical entity; each source/external-ID pair is unique. |
| Movie catalog | `movies`, `genres`, `movie_genres`, `movie_sources` | Movies and genres are many-to-many; source identities map to canonical movies. |
| Screenings | `theaters`, `showtimes` | A showtime references one movie and one theater; theater/movie/start/format is unique. No seat layout or inventory is attached. |
| Pricing | `ticket_listings`; `current_listings` view | Each snapshot targets exactly one event or showtime. View selects latest snapshot per target/source; snapshots are not individual tickets. |
| User activity | `saved_items`, `price_alerts`, `orders` | Saved items/alerts target exactly one event or movie. Each order references one price snapshot and stores quantity/transaction price. |
| Ingestion history | `sync_runs` | Records source, geographic coverage, attempt status, times, and item count. |

## 3. Original-versus-current comparison

The supplied PDF is preserved unchanged in `docs/reference/`; SHA-256:
`8a5201a674df862b9825a63325b74ca7d8ba19bdc5035a3c4dc5487664c2bbd4`.
The following covers every submitted relation and its relationship/attribute gaps.
Exact target policies and migration seams are in the booking plan.

| Submitted relation / page | Current equivalent and differences | Disposition |
|---|---|---|
| User, p. 1 | `users` contains identity, `display_name`, email, password hash, `is_admin` and creation time; the boolean encodes customer/admin rather than the PDF's role string. Email identity uses case-insensitive uniqueness. One user owns many activity/order rows. | Retain these equivalent name/role representations; connect ticket ownership, holds and resale. |
| Venue, pp. 1–2 | `venues` has name/address/capacity plus source metadata. Address/capacity can be null, unlike required address and positive capacity in PDF. | Retain unknown imported venues as discovery-only; require valid layout/capacity before booking. Document this relaxation. |
| Event, p. 2 | Existing title/start/timezone and venue FK represent an occurrence; categories/provider metadata extend it. Explicit movie/concert/sports type, positive per-user limit and resale flag are absent. Timestamp replaces separate date/time without losing local-time meaning. | Add booking policies; link movie screenings to this occurrence identity. Preserve catalog metadata and forbid incomplete/TBA booking. |
| Section, p. 2 | Missing venue FK, section name, assigned/ga mode, positive capacity and unique venue/name. | Add reusable layout sections. |
| Seat, p. 2 | Missing section FK, row/number and unique section/row/number. | Add physical seats; never treat provider listings as seats. |
| Event_Section, p. 3 | Missing event/section composite key and nonnegative occurrence-specific price. | Add event allocation; ensure section belongs to event venue. Event and Section each have many allocations. |
| Ticket, p. 3 | `ticket_listings` is price history, not equivalent. No event/section/seat/current-owner identities or available/sold/cancelled stock. | Add inventory, event/seat uniqueness for non-null seats, event/section FK and seat/section consistency. GA ticket has null seat; User has many owned tickets. |
| Order, p. 3 | `orders` holds user, one listing, quantity, unit price/currency and pending/confirmed/cancelled status; no total or failed/completed booking lifecycle. | Preserve legacy records. Introduce booking orders with user FK, nonnegative total, created time and submitted statuses. |
| Order_Item, pp. 3–4 | Missing order/ticket FKs, nonnegative price and unique order/ticket pair. | Add many lines per booking order. Ticket may occur in many historical orders after resale. |
| Payment, p. 4 | Missing order-unique FK, nonnegative amount, pending/succeeded/failed status and simulated/stripe_test method. | Add one simulated payment per booking order; Stripe test is optional, payment records are not. |
| Resale, p. 4 | No seller/ticket FKs, positive price, active/sold/cancelled offer or creation time. External seller listings do not implement owned-ticket transfer. | Add owned-ticket resale with current-owner checks and one active offer per ticket. |
| Reserve_Seat, pp. 4–5 | No user/ticket FKs, expires_at, active/completed/expired/cancelled status or exclusive active hold. | Add persisted holds; one user has many, one ticket has successive holds but at most one active. |
| Assigned / GA and concurrency, pp. 2–5 | No per-occurrence seat identity or bounded GA units. Seller eligibility and snapshot-order retries cannot prevent double booking. | Local inventory plus short locked transactions and integrity/concurrency tests. |
| Customer UI, pp. 6–7 | React demo has discovery, seller comparison, saves and simulated receipt. Seat/GA selection, countdown, payment failure/expiry, My Tickets and resale flows absent. | Keep brand/components; replace the main checkout entry and add missing states. |
| Admin UI, p. 7 | Existing admin authorization/sync are not venue layout, event publishing or sales/resale report screens. | Add booking administration/reporting; not silently stretch scope. |
| Data policy, p. 8 | Existing source/catalog/sync infrastructure is reusable. No local booking dataset yet. | Generate layouts, stock, users, bookings, ownership, payments and resale. TMDB metadata plus locally generated screenings are allowed. No provider calls during booking. |

### Keep extensions without replacing submitted semantics

Source identities, price history, matching, saved items and alerts are useful
extensions, not substitutes for the original booking relations. FastAPI replaces
the PDF's mentioned Flask integration; it does not change the relational or
transaction requirements. The PDF explicitly allows mocked payment records and
local generated stock. Real admission/payment integration is not needed.

Venue nullability, new physical booking-table names, movie occurrence bridges,
quote/idempotency fields and proposed lifecycle defaults are documented
implementation choices for review, not claims that the PDF specified them.

## 4. DBMS evidence and representative design analysis

This evaluates concepts useful to this implementation, not a requirement to
use every concept taught in the course. Existing work should be explained and
measured where it supports a project claim; new experiments remain optional
until justified by requirements or a concrete correctness question.

| Topic | Existing evidence | Limit / recommended action |
|---|---|---|
| ER and relational modeling | Canonical entities, explicit FKs, source identities, composite junction keys; [ER diagram](../schema.md) | Booking entities/relationships are absent; section 3 maps the supplied ERD/schema gaps. |
| Normalization | Source metadata and repeating performer/genre sets are separate; see analysis below | Blanket 3NF/BCNF certification is not established by a diagram or passing tests. Document actual dependencies and deliberate derived/snapshot fields. |
| SQL / relational operations | Twelve [showcase queries](../queries.sql): joins, aggregates, windows, recursive CTE, lateral queries and latest-per-source selection | Explain representative queries and expected outputs; increasing query count is unnecessary. |
| Views | `current_listings` uses `DISTINCT ON` with timestamp/id ordering; a test verifies new snapshots replace the view result while history remains | Latest stored price does not imply available inventory; query eligibility consistency is separate #21 work. |
| Indexing / physical design | Composite and covering history indexes, city/title expressions, unique email index, pending-alert partial index | Existing volume/showcase tests inspect plans; no new cost comparison was performed in this audit. Use representative plans if making performance claims. |
| Transactions / constraints | Unique conflicts protect duplicate registrations/saves/alerts; order insertion and sync commits are explicit | Current transaction semantics do not allocate seats or bound GA stock. Simulated-order idempotency remains #22 work on the inspected commit. |
| Locking / isolation | Sync advisory lock; pause/evaluation test waits on a real row lock; validation server reports READ COMMITTED | Those demonstrate specific conflict handling, not every isolation level or general serializability. No new isolation experiment is required by this audit. |
| Access control | JWT identity, ownership-filtered operations, admin dependency | These are application controls. No versioned PostgreSQL role/GRANT/RLS policy setup was found; direct database access is a different trust boundary. |

### Representative keys, functional dependencies and normal forms

Here `X → Y` means a business rule makes X determine Y. Keys/constraints were
inspected; the PDF provides constraints, not a complete formal set of functional dependencies.
The following is a bounded analysis, not a proof about every relation.

| Relation | Keys / dependencies supported by the implementation | Assessment |
|---|---|---|
| `users` | `id →` account attributes; unique `lower(email)` supplies a normalized login identity | Scalar values and no demonstrated partial/transitive non-key dependency in these attributes. Identity uniqueness is database-backed. |
| `event_sources`, analogous source maps | `id →` row attributes; non-null `(source_code, external_id) →` canonical entity/status/URL/fetch data | Both identifiers are candidate keys for these rows. Under these stated dependencies, 1NF/2NF/3NF and BCNF are supported. Source names/kinds live in `sources`, not repeated here. |
| `event_performers` | `(event_id, performer_id) → billing_order, is_headliner` | Junction attributes describe the pair. Under only this dependency, satisfies 1NF/2NF/3NF/BCNF. No uniqueness makes billing order alone an alternative key. |
| `movie_genres` | Composite primary key `(movie_id, genre_id)`; no non-key attributes | Junction relation supports the normal forms under its stated key dependency. |
| `ticket_listings` | `id →` target/source/price/currency/time; target exclusivity is a CHECK | Price is a snapshot fact. Target/source/time is not declared unique; do not invent it as a candidate key because the view uses those fields. |
| `movies`, `genres` | Surrogate keys; genre name is non-null/unique; provider IDs can be nullable/unique | Nullable identifiers are conditional business identities, not unconditional classical candidate keys. Do not assume movie title is unique. |
| `categories` | `id → parent_id, name`; `(parent_id, name)` uniqueness uses NULLS NOT DISTINCT | Root-name uniqueness is enforced even with nullable parent. Document SQL null semantics when discussing classical keys. |
| `orders` | `id →` user/listing/quantity/transaction price/currency/status | Copied price/currency require a stated historical-transaction rationale. If equality to listing values is an invariant, it adds dependencies/redundancy; a blanket 3NF claim needs qualification. The API copies them, but a simple FK does not enforce equality. |
| `events` | `id →` event attributes; `available_until` is generated from start/TBA/timezone | The stored derived value is maintained by PostgreSQL. Discuss it separately from independent base facts in a formal normalization argument. |

Atomic scalar columns support 1NF for the inspected tables; genre/performer
collections are junction rows rather than repeating columns. Composite-key
junctions avoid demonstrated partial dependencies. For the listed source and
junction relations, the stated nontrivial determinants are keys, supporting
3NF/BCNF under those assumptions. This is not enough to certify every table.

`docs/schema.md` already discusses normalization, but its schema-wide 3NF
statement needs these qualifications. Its ZIP/city discussion also requires
care: `postal_code → city,state` should not be asserted as a universal business
dependency without evidence. No postal-code decomposition is proposed here.

### Integrity and access-control interpretation

The test run demonstrated rejection of negative/reversed prices, invalid
currency/status values, missing or double targets, unknown source FKs,
case-insensitive duplicate emails, duplicate source identities/saves/alerts,
and invalid order quantity. It also verified restricted deletion of an ordered
listing, cascade behavior for user activity, and latest-price view behavior.
These are enforced database invariants for the current model, not proof that
seat inventory is safe.

Ownership/admin checks were inspected in [API dependencies](../../backend/api/deps.py)
and [watchlist helpers](../../backend/api/watchlist.py). The local Compose
configuration uses a shared configured database credential; this audit did not
inspect deployed privileges. JWT user identity is not automatically propagated
into PostgreSQL row policies. PostgreSQL documents the separate
[row-security/privilege mechanisms](https://www.postgresql.org/docs/16/ddl-rowsecurity.html).
A read-only reporting role is an optional scoped proposal if justified, not a
requirement to add roles during this audit.

## 5. Executed validation

### Isolation and environment

- macOS, Python 3.12.1, PostgreSQL **17.4** (Postgres.app).
- Project deployment configuration targets PostgreSQL **16**; that version and
  Docker were not exercised. Do not equate this run with a PostgreSQL 16 CI run.
- New temporary cluster: `/private/tmp/seatfreak-audit-20261121-jjb914sb/pgdata`.
- Port/socket identifier `55447`; socket in the private audit directory;
  `listen_addresses=''` disabled TCP connections to the database.
- Audit-only databases: `seatfreak_issue2_schema`, `seatfreak_issue2_export`,
  `seatfreak_issue2_test`; existing migration tests used `seatfreak_migrations`
  **inside this same new cluster**.
- `.env` loading disabled, requirements installed into a separate temporary
  virtualenv, no live provider keys/calls. No shared/development DB reset.

### Results

| Check | Result |
|---|---|
| Empty database → existing Alembic head | Passed; revision `0005` |
| Migrated tables vs ORM table inventory | Equal: 21 application tables; `current_listings` view present |
| Application constraints in migrated catalogs | 21 PKs, 32 FKs, 15 UNIQUE constraints, 31 CHECKs; excludes migration bookkeeping and separately defined unique indexes |
| `alembic.command.check(config)` | Passed; no generated upgrade operations reported |
| Restore committed `database/schema.sql` into second empty database | Passed, `psql` exit 0 |
| Migrated vs restored export reflection | Columns, PKs, FKs, UNIQUE definitions, indexes, and view definition matched |
| Normalized schema dump text | Seven enum CHECKs differed in cast placement; same names and ordered enum literals. Not a demonstrated semantic schema defect. |
| Existing migration/model/concurrency tests | **35 passed in 4.69 s**, `--no-cov` |

The two migration tests exercised upgrade with previously valid soldout sources
and pending orders preserved, and head → base → head. The model tests exercised
constraints/view behavior; concurrency tests exercised duplicate writes, sync,
alert locking, and the current independent-order behavior.

The order concurrency test deliberately expects 20 distinct requests to create
20 orders on the same listing. That is consistent with snapshot-based
simulated orders; it is neither a double-booking test nor proof of retry safety.

### Reproduction commands

The following repeats the focused checks in a new temporary cluster. Run from
the repository root with PostgreSQL binaries on PATH. The actual audit targets
are recorded above. Do not substitute a shared database: the existing test
fixtures drop/recreate their configured test DB.

```bash
AUDIT_DIR=$(mktemp -d /private/tmp/seatfreak-issue2.XXXXXX)
AUDIT_ROLE=$(id -un)
python3 -m venv "$AUDIT_DIR/venv"
"$AUDIT_DIR/venv/bin/pip" install -r backend/requirements.txt
initdb -D "$AUDIT_DIR/pgdata" -A trust --no-locale --encoding=UTF8
pg_ctl -D "$AUDIT_DIR/pgdata" -l "$AUDIT_DIR/postgres.log" \
  -o "-p 55447 -k $AUDIT_DIR -c listen_addresses=''" start

SEATFREAK_ENV_FILE='' \
TEST_DATABASE_URL="postgresql+psycopg://$AUDIT_ROLE@/seatfreak_issue2_test?host=$AUDIT_DIR&port=55447" \
  "$AUDIT_DIR/venv/bin/python" -m pytest --no-cov -q \
  backend/tests/test_migrations.py backend/tests/test_models.py \
  backend/tests/stress/test_concurrency.py

pg_ctl -D "$AUDIT_DIR/pgdata" stop -m fast
```

The migration probe additionally created the schema/export databases, supplied
`Config.attributes['database_url']` to Alembic, ran `upgrade(..., 'head')` and
`check(...)`, restored the committed export with `psql -v ON_ERROR_STOP=1`, and
compared reflected structures and schema-only dumps excluding `alembic_version`.

Local audit logs/summary JSON/dumps are in the temporary audit directory;
their lifetime is not guaranteed. The key results are recorded above. The
focused subset intentionally disables coverage; no fresh full-suite coverage,
frontend validation, provider verification or benchmark claim is made here.

### Recorded inconsistencies and limitations

1. **Core booking mismatch:** no seat identity, hold, stock allocation, or
   ownership relationship exists. Existing migrations working correctly does
   not make them equivalent to the intended booking model.
2. **Baseline read eligibility mismatch:** addressed by merged #21/PR #37 at
   current main; retained here as a finding against the tested `0005` baseline.
3. **Baseline order retry protection absent:** merged #22/PR #39 supplies
   legacy-order idempotency at current main. Inventory exclusivity remains absent.
4. **Computed-field metadata differs:** migration `0003` permits null
   `events.available_until`; the ORM declaration infers non-nullability.
   Alembic check still passes. The expression currently derives a value from
   non-null start data; this is metadata inconsistency, not a reproduced null
   or booking defect. Review the intended declaration in a focused follow-up.
5. **Destructive test-target trust:** test fixtures drop a configured database
   and a fixed migration scratch DB. This run was isolated safely; future
   hardening should reject application/shared targets before destructive setup.
6. **Normalization/equivalence claims exceed evidence:** documentation should
   distinguish deliberate derived/transaction copies and unverified original
   dependencies instead of declaring unconditional schema/course conformity.

## 6. Final proposed disposition

Restore the submitted booking journey while retaining catalog/imports, auth,
CI and reusable UI. Follow the [booking implementation plan](booking-implementation-plan.md):

1. Review the schema/contract and additive migration plan (A).
2. Build representative local booking seed and transaction service (B/C).
3. Integrate assigned/GA booking, expiry/payment states and My Tickets (D).
4. Complete owned-ticket resale and booking admin/reporting (E/F).
5. Collect acceptance, sample-user feedback and submission evidence (G).

The plan defines seat versus ticket, quote/hold/payment lifecycle, quota and lock
ordering, movie occurrence mapping, legacy-data treatment, dependency-aware
follow-up tickets and testable acceptance criteria. It distinguishes required
milestone behavior from proposed defaults (five-minute hold, limit accounting,
cancellation policy and first-version single-ticket resale checkout).

#27–34 have been reconciled with booking scope, including #32's seat/GA checkout
and My Tickets flow. The user approved publication of #45–50, all unassigned in
Todo, and their native dependencies have been checked for cycles. #10/#23 have
coordination notes and confirmed findings were posted on PRs #42/#43. Do not
reopen completed catalog/idempotency/seed tickets as if they were unfinished.
No schema changes or migrations are included here. Computed-column metadata and
safe destructive-test targets remain narrow hardening follow-ups, separate from
booking. Extra DBMS experiments are optional unless needed for a concrete claim.

## 7. Review and completion status

- [x] Locate/preserve the submitted PDF and review all twelve relations, ERD,
  customer/admin UI and source policy.
- [x] Compare the original attributes, constraints and relationships with code.
- [x] Validate the identified baseline in an isolated database; record exact
  revision and test limits rather than imply an unperformed fresh run.
- [x] Map appropriate DBMS evidence without requiring every course concept.
- [x] Document target scope, deviations, implementation sequence and tickets;
  update product/schema/API entry points to distinguish target from current code.
- [x] Publish approved implementation follow-ups #45–50 and reconcile the Todo
  tickets/dependencies without assigning the booking work.
- [ ] Team reviews defaults/deviations and obtains course confirmation if needed.
- [ ] Review/merge this documentation.

**The #2 work package is complete for review, not implementation.** Keep the
GitHub issue open until the documentation/decisions are reviewed and merged;
this report does not fabricate a completed booking system or scope sign-off.

### Current-main CI checkpoint

[Run 44955989696](https://github.com/adissass/seat-freak/actions/runs/44955989696)
finished with failed backend test jobs on Python 3.12 and 3.13; the frontend
build/browser job passed. Each backend job had **696 passed / 1 failed** and
100% coverage. The failure was
`test_endpoints_stay_fast_with_10k_events[/api/events-params2]`: approximately
214 ms / 205 ms against a 150 ms assertion. This identifies the failing check,
not its root cause; investigate query/runtime behavior and benchmark conditions
before changing the threshold. [#44](https://github.com/adissass/seat-freak/issues/44)
tracks that investigation and is assigned to Awab. Do not claim current main is
green based on older local validation. No unrelated runtime fix is included here.

### Technical references

- [PostgreSQL 16 constraints](https://www.postgresql.org/docs/16/ddl-constraints.html)
  explains enforced checks, references and SQL null/uniqueness semantics.
- [Transaction isolation](https://www.postgresql.org/docs/16/transaction-iso.html)
  distinguishes specific concurrency tests from broader isolation guarantees.
- [Using EXPLAIN](https://www.postgresql.org/docs/16/using-explain.html) supports
  evaluating actual plans; existing plan assertions are not portable timing
  promises or before/after experiments.
- These technical references are not the course rubric or evidence of course
  approval.
