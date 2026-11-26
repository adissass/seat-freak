# Owned-ticket resale — #48

My Tickets → list/edit an owned ticket → public/event-filtered Resale market →
existing hold/confirmation → buyer ownership and persisted receipt.

The existing schema, decimal money models, auth, checkout, idempotency, receipts
and design are reused. No migration, dependency, wallet or second checkout engine.

## Guarantees and evidence

- Only current owners can list eligible future tickets, at positive finite prices.
  One active offer per ticket; self-purchase and changes to held offers are rejected.
- Buyer/seller user rows lock in ascending ID order before ticket rows. Offers and
  ownership are re-read under those locks; quote changes, expiry and quotas are
  checked before confirmation. PostgreSQL races cover competing buyers and
  simultaneous transfers in opposite directions without deadlock.
- Success transfers the same ticket, completes hold/order/items/payment and marks
  the offer sold in one transaction. Failed payment or expiry keeps seller ownership.
  Previous owners cannot cancel/resell the transferred ticket. Prior transaction
  amounts and payment rows are preserved; resale order lines retain the offer ID.
- `/resale` is public and optionally filtered by event; held/sold/ineligible offers
  are hidden. `/resale/mine` is account-scoped and retains history. Event details and
  the navbar provide entry points; My Tickets provides creation/management.
- Shared checkout supports resale even when primary stock is sold out. Controlled
  desktop/mobile cases cover expiry, failed payment, held-offer rejection, account
  isolation and replay after a lost confirmation with the original key/body.

Validation: **823 PostgreSQL backend tests**, **100% line/branch coverage**, Ruff,
**25 frontend unit tests**, **88 desktop/mobile browser tests**, API production
build and **4 real seeded-API smoke scenarios** passed. The ordinary browser run
skips the four opt-in smoke scenarios when no target is configured.

## Real-API proof

Captured at 1440px desktop / 390px mobile from this branch using committed seed
data in an isolated PostgreSQL 17 database. Synthetic seller and buyer accounts
used the real API; only the test-port transport is bridged. Fonts/transitions
settled before capture. No tokens or passwords are visible.

1. [Seller lists an owned ticket and edits its price](01-owner-listing-desktop.png).
2. [Buyer browses event-filtered marketplace](02-marketplace-mobile.png).
3. [Shared checkout holds the resale quote](03-resale-hold-mobile.png).
4. [Persisted $60 transfer receipt after reload](04-transferred-receipt-mobile.png).
5. [Buyer owns the same ticket ID at its recorded resale price](05-buyer-ticket-mobile.png).
6. [Seller no longer owns it; original $25 transaction remains](06-seller-history-mobile.png).

The smoke also verifies that the seller cannot change the price while the buyer
holds the ticket and that the seller's listing becomes sold after transfer.

To reproduce, use the standard dependency/browser setup, run backend tests against
a disposable test database and browser tests normally. For screenshots and real
integration, start a separate migrated/seeded backend, then from `frontend`:

```sh
SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api npx playwright test --project=api-smoke
```

Use fresh disposable stock: smoke tests consume inventory and create accounts and
orders. The payment-failure/expiry UI scenarios are controlled tests; the default
server payment simulator succeeds. No real charges, payouts or admission are
claimed. Administration/reports remain #49; submission/user evidence remains #50.
