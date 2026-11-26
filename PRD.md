# Seat Freak — product scope

Seat Freak lets customers discover movies, concerts and sports, choose seats or
general-admission tickets, and complete a simulated booking backed by local
PostgreSQL inventory. Customers can view owned tickets and resell them when the
event allows it. Administrators configure events and layouts and inspect sales.

## Authority

The [submitted conceptual, logical and UI milestone](docs/reference/conceptual-logical-ui-design.pdf)
is the original design evidence. The user confirmed seat selection as core.
The [schema reconciliation](docs/dbms/schema-reconciliation.md) records gaps;
the [booking plan](docs/dbms/booking-implementation-plan.md) records proposed
implementation details and deviations. No instructor approval of deviations is
assumed. Earlier comparison-oriented working plans describe historical drift.

## Required flow and milestones

1. Discover a configured event or movie screening; select assigned seats or GA quantity.
2. Sign in, hold inventory, review the countdown and complete simulated payment.
3. Read a persisted confirmation and My Tickets; handle expiry and payment failure.
4. List an owned ticket for resale and transfer it through a safe checkout.
5. Configure venue layouts/events through admin screens and inspect sales/resale reports.
6. Validate with sample users, evaluate success measures, and submit the screen
   PDF plus final write-up, sources, links and presentation material.

Provider APIs supply catalog metadata. Generated layouts, inventory, showtimes
and simulated payments are permitted. Imported events without local inventory
remain discovery-only. Comparison, saved items and alerts supplement booking;
they do not replace seats, holds, ownership or payment records.

## Current state and exclusions

The current backend implements catalog/search, authentication, saved items,
alerts and legacy price-snapshot orders. React has API-backed discovery/accounts
and a separate fixture-based demo. Revision `0008` adds the inventory/hold/order/payment/resale schema and
[typed API handoff](docs/booking-api-contract.md). The primary booking service/API
supports holds, simulated payment, owned tickets and cancellation. React connects
assigned/GA and linked screening selection, hold review/recovery, persisted
receipts, My Tickets and cancellation. Owner listings, a public resale market and
atomic resale transfers are implemented through the shared booking flow.
Admin screens configure venue/section/seat drafts, publish bounded event and linked screening inventory, and report stored primary/resale transactions. #46 supplies representative seed scenarios. Final user evaluation and submission evidence remain under #50.

Keep FastAPI, PostgreSQL and the approved React visual direction. Real purchases,
real admission tickets and real payment processing are excluded. Stripe test
mode is optional. Use suitable DBMS concepts to prove correctness and explain
the design; demonstrating every course concept is not a product requirement.
