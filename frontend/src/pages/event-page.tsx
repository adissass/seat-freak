import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, CalendarDays, MapPin } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { EventPoster } from "@/components/events/event-poster";
import { SellerComparison } from "@/components/events/seller-comparison";
import { SaveButton } from "@/components/events/save-button";
import { PageState } from "@/components/page-state";
import { getEvent } from "@/data/events";
import { eventWhen, fromFixture } from "@/data/catalog";
import { isApiMode } from "@/lib/config";
import { ApiEventPage } from "./api-event-page";

export function EventPage() {
  return isApiMode ? <ApiEventPage /> : <DemoEventPage />;
}

function DemoEventPage() {
  const { eventId } = useParams();
  const [params, setParams] = useSearchParams();
  const event = getEvent(eventId);
  if (!event) return <NotFound />;
  const view = fromFixture(event);
  const when = eventWhen(view, true);
  const listing =
    event.listings.find((l) => l.id === params.get("listing")) ??
    event.listings[0];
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
            <Badge variant="outline">{event.category}</Badge>
            <Badge variant="secondary">Demo event</Badge>
          </div>
        </div>
        <SaveButton eventId={event.id} />
      </div>
      <div className="event-detail-grid">
        <div>
          <EventPoster event={view} large />
          <dl className="event-facts">
            <div>
              <dt>
                <CalendarDays aria-hidden="true" />
                When
              </dt>
              <dd>
                {when.date} · {when.time}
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
                {event.city}
              </dd>
            </div>
          </dl>
          <Separator />
          <section className="about-event">
            <h2>The night ahead.</h2>
            <p>{event.description}</p>
            <p className="fine-print">
              This is a fictional event for the frontend preview.
            </p>
          </section>
        </div>
        <section className="comparison-panel">
          <h2>
            Same night.
            <br />
            Your choice of price.
          </h2>
          <p>Compare the listings, then choose your ticket.</p>
          <SellerComparison
            event={event}
            value={listing.id}
            onChange={(id) => setParams({ listing: id }, { replace: true })}
          />
          <Button
            className="w-full"
            render={<Link to={`/checkout/${event.id}?listing=${listing.id}`} />}
            nativeButton={false}
          >
            Continue to demo checkout
            <ArrowRight data-icon="inline-end" />
          </Button>
          <p className="fine-print">
            No payment, reservation, or real ticket purchase.
          </p>
        </section>
      </div>
    </div>
  );
}
export function NotFound() {
  return (
    <div className="container page-section">
      <PageState
        title="This page isn’t on the lineup."
        description={
          isApiMode
            ? "The event or page couldn’t be found. It may have been removed from the catalog."
            : "The event or page couldn’t be found. Browse the demo lineup to start again."
        }
        action={
          <Button render={<Link to="/" />} nativeButton={false}>
            Explore events
            <ArrowRight data-icon="inline-end" />
          </Button>
        }
      />
    </div>
  );
}
