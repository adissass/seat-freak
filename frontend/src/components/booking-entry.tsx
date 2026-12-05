import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { api, id } from "@/lib/api";
import { bookingMoney } from "@/lib/booking";
import { useResource } from "@/lib/use-resource";
import type { Inventory } from "@/lib/booking";

export function BookingEntry({
  eventId,
  screening = false,
}: {
  eventId: number;
  screening?: boolean;
}) {
  const stock = useResource(`inventory:${eventId}`, (signal) =>
    api<Inventory>(`/booking/events/${id(eventId)}/inventory`, { signal }),
  );
  const prices = stock.data?.sections.map((s) => s.price) ?? [];
  const minimum = prices.length
    ? prices.reduce((a, b) => (Number(a) < Number(b) ? a : b))
    : null;
  return (
    <section
      className="booking-entry"
      aria-label={screening ? "Screening tickets" : "Local tickets"}
    >
      <div>
        <h2>{screening ? "Book this showing" : "Tickets"}</h2>
        {stock.loading && <p role="status">Checking tickets…</p>}
        {stock.error && <p>Ticket availability couldn’t be checked.</p>}
        {stock.data?.booking_state === "bookable" && (
          <>
            {minimum && (
              <p className="price">
                From {bookingMoney(minimum)} <small>per ticket</small>
              </p>
            )}
            <p>Choose seats or general admission.</p>
          </>
        )}
        {stock.data && stock.data.booking_state !== "bookable" && (
          <p>
            {stock.data.booking_state === "unconfigured"
              ? "Booking isn’t available here for this event."
              : "No tickets available right now."}
          </p>
        )}
      </div>
      {stock.error && (
        <Button variant="outline" onClick={stock.reload}>
          Retry inventory
        </Button>
      )}
      {stock.data?.booking_state === "bookable" && (
        <Button
          role="link"
          nativeButton={false}
          render={<Link to={`/book/events/${eventId}`} />}
        >
          {screening ? "Choose local tickets" : "Choose tickets"}
        </Button>
      )}
      {!screening && (
        <Link to={`/resale?event_id=${eventId}`}>View resale tickets</Link>
      )}
    </section>
  );
}
