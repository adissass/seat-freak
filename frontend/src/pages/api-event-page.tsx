import { Link, useLocation, useParams } from "react-router-dom";
import { ArrowLeft, ArrowUpRight, Bookmark, CalendarDays, MapPin, Ticket } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { EventPoster } from "@/components/events/event-poster";
import { LoadError } from "@/components/load-error";
import { eventWhen, formatPrice } from "@/data/catalog";
import { getApiEvent, type EventDetailView, type SourceOffer } from "@/data/event-api";
import { useAsync } from "@/lib/use-async";
import { signInPath, useAuth } from "@/lib/auth";
import { NotFound } from "./event-page";

const HISTORY_ROWS = 8;
const STATUS_LABELS: Record<string, string> = {
  onsale: "On sale",
  offsale: "Off sale",
  soldout: "Sold out",
  cancelled: "Cancelled",
  unknown: "Status unknown",
};

export function ApiEventPage() {
  const { eventId } = useParams();
  const result = useAsync((signal) => getApiEvent(eventId, signal), eventId ?? "");
  if (result.status === "loading")
    return (
      <div className="container page-section" aria-busy="true" aria-label="Loading event">
        <Skeleton className="h-12 w-1/2" />
        <div className="event-detail-grid">
          <Skeleton className="event-poster poster-large" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    );
  if (result.status === "error")
    return (
      <div className="container page-section">
        <LoadError what="this event" error={result.error} onRetry={result.retry} />
      </div>
    );
  if (!result.data) return <NotFound />;
  return <EventDetail event={result.data} />;
}

function EventDetail({ event }: { event: EventDetailView }) {
  const when = eventWhen(event, true);
  const zoneNote = event.timeTba
    ? "The time hasn’t been announced."
    : event.timezone
      ? null
      : "This event has no timezone, so the time is shown in UTC.";
  return (
    <div className="container page-section">
      <Link to="/" className="back-link">
        <ArrowLeft aria-hidden="true" />
        All events
      </Link>
      <div className="event-page-heading">
        <div>
          <h1>{event.name}</h1>
          <div className="event-badges">
            {event.category && <Badge variant="outline">{event.category}</Badge>}
            {event.status !== "scheduled" && <Badge variant="destructive">{capitalize(event.status)}</Badge>}
          </div>
        </div>
        <SaveGate />
      </div>
      <div className="event-detail-grid">
        <div>
          <EventPoster event={event} large />
          <dl className="event-facts">
            <div>
              <dt>
                <CalendarDays aria-hidden="true" />
                When
              </dt>
              <dd>
                {when.date} · {when.time}
                {zoneNote && <span className="fact-note">{zoneNote}</span>}
              </dd>
            </div>
            <div>
              <dt>
                <MapPin aria-hidden="true" />
                Where
              </dt>
              <dd>
                {event.venue}
                <br />
                {event.address ? `${event.address}, ${event.city}` : event.city}
              </dd>
            </div>
          </dl>
          <Separator />
          <section className="about-event">
            <h2>The night ahead.</h2>
            <p>{event.description ?? "No description yet."}</p>
            {event.performers.length > 0 && (
              <p>
                With{" "}
                {event.performers
                  .map((p) => p.name)
                  .join(", ")}
                .
              </p>
            )}
          </section>
        </div>
        <section className="comparison-panel" aria-labelledby="offers-heading">
          <h2 id="offers-heading">
            Where it’s listed.
            <br />
            What it costs.
          </h2>
          <p>Stored prices from each source. These are provider offers, not seats held for you.</p>
          {event.offers.length ? (
            <ul className="offer-list" aria-label="Provider offers">
              {event.offers.map((offer, i) => (
                <OfferRow key={`${offer.source}-${i}`} offer={offer} cheapest={offer.price !== null && offer.price === event.fromPrice} />
              ))}
            </ul>
          ) : (
            <p className="offer-empty">No source has listed this event with a price yet.</p>
          )}
          {event.history.length > 0 && <PriceHistory history={event.history} />}
          <div className="booking-gate">
            <Button className="w-full" disabled aria-describedby="booking-gated">
              <Ticket data-icon="inline-start" />
              Booking coming soon
            </Button>
            <p id="booking-gated" className="fine-print">
              Seat and general admission booking isn’t available for API events yet. No price here means no stored
              offer, not that tickets are gone.
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}

function SaveGate() {
  const { status } = useAuth();
  const { pathname } = useLocation();
  if (status !== "signed-in")
    return (
      <div className="gated-action">
        <Button variant="outline" render={<Link to={signInPath(pathname)} />} nativeButton={false}>
          <Bookmark data-icon="inline-start" />
          Sign in to save
        </Button>
        <p className="fine-print">You’ll come back to this event.</p>
      </div>
    );
  return (
    <div className="gated-action">
      <Button variant="outline" disabled aria-describedby="save-gated">
        <Bookmark data-icon="inline-start" />
        Save event
      </Button>
      <p id="save-gated" className="fine-print">
        Saving to your account is coming soon.
      </p>
    </div>
  );
}

function OfferRow({ offer, cheapest }: { offer: SourceOffer; cheapest: boolean }) {
  return (
    <li className="offer-row" data-available={offer.available}>
      <div className="seller-copy">
        <span className="seller-name">
          {offer.label}
          {cheapest && <Badge variant="secondary">Lowest available</Badge>}
          {!offer.available && <Badge variant="outline">Not selling</Badge>}
        </span>
        <span className="seller-description">
          {STATUS_LABELS[offer.saleStatus] ?? capitalize(offer.saleStatus)}
          {offer.price && ` · ${offer.priceKind === "estimate" ? "estimate" : "stored price"} from ${formatFetched(offer.fetchedAt)}`}
        </span>
        {offer.url && offer.available && (
          <a className="offer-link" href={offer.url} target="_blank" rel="noopener noreferrer">
            View on {offer.label}
            <ArrowUpRight aria-hidden="true" />
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
      </div>
      <span className="seller-price">
        {offer.price ? (
          <>
            {offer.priceKind === "estimate" && <span className="price-label">Est. </span>}
            {formatPrice(offer.price)}
          </>
        ) : (
          <span className="price-label">No price</span>
        )}
      </span>
    </li>
  );
}

function PriceHistory({ history }: { history: EventDetailView["history"] }) {
  return (
    <details className="price-history">
      <summary>Price history ({history.length})</summary>
      <table>
        <thead>
          <tr>
            <th scope="col">Checked</th>
            <th scope="col">Source</th>
            <th scope="col">From</th>
          </tr>
        </thead>
        <tbody>
          {history.slice(0, HISTORY_ROWS).map((h, i) => (
            <tr key={i}>
              <td>{formatFetched(h.fetchedAt)}</td>
              <td>{h.source}</td>
              <td>{h.price ? formatPrice(h.price) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="fine-print">History includes sellers that have stopped selling.</p>
    </details>
  );
}

function formatFetched(value: string) {
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(
    new Date(value),
  );
}

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}
