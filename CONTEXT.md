# Seat Freak

Vocabulary for the intended local booking system; see [PRD.md](PRD.md) for scope
and the [booking plan](docs/dbms/booking-implementation-plan.md) for implementation status.

## Language

**Event**: One scheduled performance at a venue, including a configured movie screening.
_Avoid_: using a movie title or a provider record as a bookable performance.

**Seat**: A physical place in an assigned-seating section, reusable across events.
_Avoid_: ticket, inventory unit.

**Ticket**: One event-specific inventory unit, optionally tied to a seat, with a current ownership state. GA tickets have no seat.
_Avoid_: provider price snapshot, seller listing.

**Hold**: A user's temporary exclusive reservation of a ticket, with server-enforced expiry. It is not ownership.
_Avoid_: keeping a database transaction open for checkout.

**Booking order**: A persisted simulated purchase with individual ticket lines and a payment result.
_Avoid_: treating an existing legacy order as proof of ticket ownership.

**Legacy selection order**: The current `orders` record of listing, quantity and price; it allocates no inventory.
_Avoid_: confirmed seat booking.

**Provider listing**: A stored external price observation for discovery/comparison, without local stock guarantees.
_Avoid_: resale offer, available seat.

**Resale**: An owner's offer to transfer an existing ticket to another customer when the event permits it.
_Avoid_: comparing prices from external sellers.

**Simulated payment**: A persisted booking payment result with no real charge or admission entitlement.
_Avoid_: real purchase, provider reservation.
