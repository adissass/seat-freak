import { useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { ArrowLeft, ArrowRight, Check, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import { OrderSummary } from "@/components/events/order-summary";
import { EventPoster } from "@/components/events/event-poster";
import { fromFixture } from "@/data/catalog";
import { PageState } from "@/components/page-state";
import { getEvent, formatDate, formatTime, formatMoney } from "@/data/events";
import { useDemo } from "@/lib/demo-context";
import { NotFound } from "./event-page";

export function CheckoutPage() {
  const { eventId } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { setOrder } = useDemo();
  const [quantity, setQuantity] = useState(2);
  const event = getEvent(eventId);
  if (!event) return <NotFound />;
  const listing = event.listings.find((l) => l.id === params.get("listing"));
  if (!listing)
    return (
      <div className="container page-section">
        <PageState
          title="Choose a listing first."
          description="Return to the event to compare sellers and choose your ticket."
          action={
            <Button
              render={<Link to={`/events/${event.id}`} />}
              nativeButton={false}
            >
              Compare listings
            </Button>
          }
        />
      </div>
    );
  function confirm() {
    if (!event || !listing) return;
    setOrder({ event, listing, quantity });
    navigate("/confirmation", { replace: true });
  }
  return (
    <div className="container page-section">
      <Link
        to={`/events/${event.id}?listing=${listing.id}`}
        className="back-link"
      >
        <ArrowLeft aria-hidden="true" />
        Back to comparison
      </Link>
      <div className="section-heading">
        <div>
          <h1>One good night, coming up.</h1>
          <p>Review your selection. This checkout is a simulation.</p>
        </div>
        <Badge variant="secondary">Demo checkout</Badge>
      </div>
      <div className="checkout-layout">
        <div>
          <div className="checkout-event">
            <EventPoster event={fromFixture(event)} />
            <div>
              <h2>{event.name}</h2>
              <p>
                {formatDate(event.startsAt)} · {formatTime(event.startsAt)} ET
                <br />
                {event.venue}
                <br />
                {event.city}
              </p>
              <p className="checkout-seller">
                {listing.description} · {listing.seller}
              </p>
            </div>
          </div>
          <FieldGroup>
            <Field className="quantity-field">
              <FieldLabel htmlFor="ticket-quantity">Ticket quantity</FieldLabel>
              <NativeSelect
                id="ticket-quantity"
                value={quantity}
                onChange={(e) => setQuantity(Number(e.target.value))}
              >
                {[1, 2, 3, 4].map((n) => (
                  <NativeSelectOption key={n} value={n}>
                    {n} {n === 1 ? "ticket" : "tickets"}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </FieldGroup>
          <Alert role="note" className="demo-notice">
            <Info aria-hidden="true" />
            <AlertTitle>No card details. No charge.</AlertTitle>
            <AlertDescription>
              Confirming creates a preview receipt for this session. It does not
              reserve tickets or place an order with a seller.
            </AlertDescription>
          </Alert>
        </div>
        <OrderSummary listing={listing} quantity={quantity}>
          <Button className="w-full" onClick={confirm}>
            Confirm simulated order
            <ArrowRight data-icon="inline-end" />
          </Button>
        </OrderSummary>
      </div>
    </div>
  );
}

export function ConfirmationPage() {
  const { order } = useDemo();
  if (!order)
    return (
      <div className="container page-section">
        <PageState
          title="No demo order to show."
          description="Preview receipts are kept for this session only. Choose an event to try a simulated checkout."
          action={
            <Button render={<Link to="/" />} nativeButton={false}>
              Explore events
            </Button>
          }
        />
      </div>
    );
  return (
    <div className="container page-section confirmation-page">
      <div className="confirmation-heading">
        <Check aria-hidden="true" />
        <h1>You’re on the demo list.</h1>
        <p>Your simulated order is confirmed. Make a night of it.</p>
      </div>
      <section
        className="admission-receipt"
        aria-label="Simulated order receipt"
      >
        <div>
          <Badge variant="outline">Simulated order</Badge>
          <h2>{order.event.name}</h2>
          <p>
            {formatDate(order.event.startsAt)} ·{" "}
            {formatTime(order.event.startsAt)} ET
            <br />
            {order.event.venue} · {order.event.city}
          </p>
          <dl>
            <div>
              <dt>Tickets</dt>
              <dd>
                {order.quantity} × {order.listing.description}
              </dd>
            </div>
            <div>
              <dt>Seller</dt>
              <dd>{order.listing.seller}</dd>
            </div>
            <div>
              <dt>Demo total</dt>
              <dd className="price">
                {formatMoney(order.quantity * order.listing.priceCents)} USD
              </dd>
            </div>
          </dl>
        </div>
        <div className="receipt-stub">
          <span>SEAT FREAK</span>
          <strong>SF—DEMO</strong>
          <p>
            Illustrative receipt
            <br />
            Not valid for admission
          </p>
        </div>
      </section>
      <p className="fine-print">
        No payment was taken. No real tickets were issued. Seller fees are not
        included.
      </p>
      <Button render={<Link to="/" />} nativeButton={false}>
        Explore another event
        <ArrowRight data-icon="inline-end" />
      </Button>
    </div>
  );
}
