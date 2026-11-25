# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People discovering and booking tickets for live events and movies. The audience is not restricted to students or Blacksburg.

## Product Purpose

Find an event or movie screening, choose assigned seats or GA tickets, complete a simulated booking, and manage owned tickets/resale. See [PRD.md](PRD.md) and the [booking plan](docs/dbms/booking-implementation-plan.md) for scope and implementation stages.

## Capabilities and Constraints

The implemented backend supports event/movie discovery, source listings, accounts, watchlists, alerts and legacy selection orders. It does not yet allocate seats, hold inventory, persist payments or transfer owned tickets. The target uses generated local inventory and simulated payments; external seller links do not implement booking.

Revision `0008` adds the booking schema and [typed handoff](docs/booking-api-contract.md), including screening-to-event links. Booking routes/services and UI remain follow-up work.

The React frontend supports an explicit API mode for events, movie catalogs and showtimes, seller comparison, authentication, persisted saved items, price alerts, and simulated orders/receipts. A separate demo mode retains fictional fixtures and session-only state. The HTML toolkit is retained as the original visual reference.

## Brand Commitments

The product name is Seat Freak. The approved Record Store Index direction uses cobalt blue, orange, pale neutral surfaces, and the bundled Barlow fonts. See DESIGN.md for tokens and layout rules.

## Evidence on Hand

The repository contains API schemas, seed data, an HTML design reference, and a React demo with desktop/mobile browser tests. Examples must label fictional event data and simulated checkout clearly. There are no verified commercial savings claims or testimonials.

## Open Decisions

The lifecycle defaults from #2 need explicit review when implementing #47. Assigned/GA selection, holds, simulated payments, owned tickets, resale and admin flows are milestone scope. Demo receipts and saved items reset on reload; no real payments or reservations occur.

Legacy API checkout retains a purchase identity across refreshes and safely retries uncertain selection orders. Separate intentional purchases receive new keys. These orders do not allocate local tickets or implement the planned booking flow.
