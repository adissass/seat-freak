import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { api, id } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import type { Inventory } from "@/lib/booking";

export function BookingEntry({ eventId }: { eventId: number }) {
  const stock = useResource(`inventory:${eventId}`, (signal) =>
    api<Inventory>(`/booking/events/${id(eventId)}/inventory`, { signal }),
  );
  return (
    <section className="booking-entry" aria-label="Local tickets">
      <div>
        <h2>Make it your night.</h2>
        {stock.loading && <p role="status">Checking local inventory…</p>}
        {stock.error && (
          <p>
            Local inventory couldn’t be checked. Provider prices do not indicate
            seat availability.
          </p>
        )}
        {stock.data && (
          <p>
            {stock.data.booking_state === "bookable"
              ? "Choose your seats or general admission. Local inventory, simulated payment."
              : stock.data.booking_state === "unconfigured"
                ? "Discovery only. Local booking is not configured for this event."
                : "Local tickets are unavailable right now."}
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
          Choose tickets
        </Button>
      )}
      <Link to={`/resale?event_id=${eventId}`}>
        Resale tickets for this event
      </Link>
    </section>
  );
}
