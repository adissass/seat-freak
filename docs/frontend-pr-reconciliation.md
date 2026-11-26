# Frontend PR reconciliation

November 25, 2026. Baseline: `4a6a5b0` (merged booking seed/service and API accessibility repairs).

Keep main's `frontend/src/lib/api.ts`, `auth-context.tsx`, `use-resource.ts` and API route tree as the canonical implementation. Awab's #55/#56 preceded Nate's overlapping main commit; their useful behavior and tests are adapted here without installing a second request layer or session provider.

## PR decisions

| PR        | Reconciliation                                                                                                                                                                                                                              | Recommended disposition after review                                                                       |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| #42 / #23 | Update original branch against main. Preserve the dated provider audit, sanitized fixtures and parser tests. Earlier reproduction/price-scope findings are fixed.                                                                           | Merge after fresh CI passes. No new provider audit is claimed.                                             |
| #43 / #10 | Keep fixture movie catalog/details/showtimes in `DemoApp`; preserve all API routes. Scope demo grids/showtime styles so API screens retain their layout.                                                                                    | Merge after fresh CI passes.                                                                               |
| #55 / #27 | Main already supplies canonical IDs, API catalogs, mapping, errors, loading/retry, paging and request cancellation. Port date filters, safe formatters, provider status, stale-response coverage and real seeded-API smoke.                 | After this reconciliation merges, close #55 as superseded with links to the replacement and retained work. |
| #56 / #28 | Keep main's storage policy, `/auth/me` verification, generation guards, explicit registration/login and same-app return paths. Add expiry explanation and coverage for keyboard login, blocked storage, restoration/retry and timer expiry. | After this reconciliation merges, close #56 as superseded; it remains stacked on #55 until then.           |

No PR or issue is closed by this reconciliation branch.

## Acceptance evidence and boundaries

| Ticket                   | Evidence retained or added                                                                                                                                                                                                                              | Remaining boundary                                                                                                                                                                                                         |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| #27 public discovery     | Supported search/category/city/date/sort/paging; date bounds include the selected Eastern local day across DST. Invalid ranges send no request. Safe IDs and unavailable metadata remain explicit. Delayed search results cannot replace newer results. | Broader shareable discovery state belongs to #34.                                                                                                                                                                          |
| #27 provider eligibility | Available prices and unpriced/unavailable source records stay visible. Malformed currencies and timezones cannot crash the screen. Unknown provider prices do not claim missing local inventory.                                                        | Discovery no longer starts a new listing-based checkout.                                                                                                                                                                   |
| #28 account state        | Existing registration/login, `/auth/me`, explicit logout, protected 401 handling, account-change guards and safe return paths remain. Added browser tests cover keyboard errors, memory-only storage, failed restoration/retry and expiry.              | No refresh token, server revocation or second backend auth system.                                                                                                                                                         |
| #27/#28 integration      | Opt-in browser smoke forwards actual requests/responses to a disposable migrated/seeded FastAPI server; CI runs it alongside unit and mocked browser tests.                                                                                             | Ordinary mocked tests remain offline. Never aim mutation smoke tests at a database containing data you need.                                                                                                               |
| #32 booking              | Backend seat/GA inventory, holds, confirmation and owned tickets are already live. API discovery labels provider observations separately and explains that local booking UI is pending.                                                                 | Build selection/hold/payment/My Tickets screens with canonical event/ticket/hold identities. Legacy selection-order routes/history remain for compatibility and regression coverage, not as the discovery booking handoff. |

Proposed issue closure: #23 with #42, #10 with #43, and #27/#28 only after this replacement is reviewed, tested and merged. Keep #29/#32/#34 and the other independent frontend milestones separate; this comparison is not evidence that every acceptance criterion of those tickets is complete.

## Provenance

- Awab's #55 head: `d525bb2`; #56 head: `c35a831`.
- Main's overlapping implementation: Nate's `b5bf9bf`.
- Date conversion and smoke/test cases adapt Awab's existing work to main's interfaces. Original PR branches and review history remain available.

Fresh provider calls and production data are outside this verification. Prices, generated stock and payments in the seed are illustrative/simulated.
