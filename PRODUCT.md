# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People discovering and booking tickets for live events and movies. The audience is not restricted to students or Blacksburg.

## Product Purpose

Find an event or movie screening, choose assigned seats or GA tickets, complete a simulated booking, and manage owned tickets/resale. See [PRD.md](PRD.md) and the [booking plan](docs/dbms/booking-implementation-plan.md) for scope and implementation stages.

## Capabilities and Constraints

The implemented backend supports event/movie discovery, source listings, accounts, watchlists, alerts and legacy selection orders. It also supports primary assigned-seat/GA holds, simulated booking/payment, owned tickets and cancellation using configured local inventory. Owned-ticket resale is implemented through the shared booking flow, with a public marketplace and seller management. Admin screens configure local layouts/events, publish bounded stock and report stored primary/resale transactions. External seller links do not implement local booking.

Revision `0008` adds the booking schema and [typed handoff](docs/booking-api-contract.md), including screening-to-event links. Primary routes are mounted under `/api/booking`. React supports assigned/GA selection, caller-owned hold countdown/recovery, simulated confirmation, persisted receipts, My Tickets and eligible cancellation. Configured movie screenings use the same flow; unconfigured imports remain discovery-only.

The React frontend supports an explicit API mode for events, movie catalogs and showtimes, seller comparison, authentication, persisted saved items, price alerts, and simulated orders/receipts. A separate demo mode retains fictional fixtures and session-only state. The HTML toolkit is retained as the original visual reference.

## Brand Commitments

The product name is Seat Freak. The approved Record Store Index direction uses cobalt blue, orange, pale neutral surfaces, and the bundled Barlow fonts. See DESIGN.md for tokens and layout rules.

## Evidence on Hand

The repository contains API schemas, seed data, an HTML design reference, and a React demo with desktop/mobile browser tests. Examples must label fictional event data and simulated checkout clearly. There are no verified commercial savings claims or testimonials.

## Open Decisions

Primary booking uses the documented five-minute hold, quota and idempotency policies. Booking administration is implemented; owned-ticket resale uses the existing hold/confirmation flow. The independent React demo still resets receipts/saves on reload and makes no API requests; API booking persists local simulated ownership, never real admission or charges.

Legacy API checkout retains a purchase identity across refreshes and safely retries uncertain selection orders. Separate intentional purchases receive new keys. These orders do not allocate local tickets or implement the planned booking flow.
