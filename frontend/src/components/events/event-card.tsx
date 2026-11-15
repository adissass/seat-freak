import { Link } from "react-router-dom";
import { ArrowRight, MapPin } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EventPoster } from "./event-poster";
import { SaveButton } from "./save-button";
import {
  formatDate,
  formatMoney,
  formatTime,
  lowestPrice,
} from "@/data/events";
import type { Event } from "@/data/events";

export function EventCard({ event }: { event: Event }) {
  return (
    <article className="event-card">
      <Link
        to={`/events/${event.id}`}
        aria-label={`View ${event.name}`}
        className="poster-link"
      >
        <EventPoster event={event} />
      </Link>
      <div className="event-card-heading">
        <h3>
          <Link to={`/events/${event.id}`}>{event.name}</Link>
        </h3>
        <SaveButton eventId={event.id} compact />
      </div>
      <p className="event-time">
        {formatDate(event.startsAt)} · {formatTime(event.startsAt)} ET
      </p>
      <p className="event-location">
        <MapPin aria-hidden="true" />
        {event.venue} · {event.city}
      </p>
      <div className="event-card-actions">
        <div className="price">
          <span className="price-label">From </span>
          {formatMoney(lowestPrice(event))}
          <span className="price-unit"> / ticket</span>
        </div>
        <Button
          nativeButton={false}
          render={<Link to={`/events/${event.id}`} />}
        >
          Compare
          <ArrowRight data-icon="inline-end" />
        </Button>
      </div>
    </article>
  );
}
