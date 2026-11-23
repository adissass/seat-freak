import { Link } from "react-router-dom";
import { ArrowRight, MapPin } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EventPoster } from "./event-poster";
import { SaveButton } from "./save-button";
import { eventWhen, formatPrice, type EventView } from "@/data/catalog";

export function EventCard({ event, canSave = true }: { event: EventView; canSave?: boolean }) {
  const when = eventWhen(event);
  return (
    <article className="event-card">
      <Link to={`/events/${event.key}`} aria-label={`View ${event.name}`} className="poster-link">
        <EventPoster event={event} />
      </Link>
      <div className="event-card-heading">
        <h3>
          <Link to={`/events/${event.key}`}>{event.name}</Link>
        </h3>
        {canSave && <SaveButton eventId={event.key} compact />}
      </div>
      <p className="event-time">
        {when.date} · {when.time}
      </p>
      <p className="event-location">
        <MapPin aria-hidden="true" />
        {event.venue} · {event.city}
      </p>
      <div className="event-card-actions">
        <EventPrice event={event} />
        <Button nativeButton={false} render={<Link to={`/events/${event.key}`} />}>
          {event.priceKind === "demo" ? "Compare" : "Details"}
          <ArrowRight data-icon="inline-end" />
        </Button>
      </div>
    </article>
  );
}

export function EventPrice({ event }: { event: EventView }) {
  if (!event.fromPrice) return <div className="price price-missing">No current price</div>;
  return (
    <div className="price">
      <span className="price-label">{event.priceKind === "estimate" ? "Est. from " : "From "}</span>
      {formatPrice(event.fromPrice)}
      <span className="price-unit"> / ticket</span>
    </div>
  );
}
