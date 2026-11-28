import { useEffect, useRef, useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { Button } from "@/components/ui/button";
import { PageState } from "@/components/page-state";
import { RequestState, SignInPrompt } from "@/components/api-common";
import { BookingProgress } from "@/components/booking-progress";
import { BookingSummary } from "@/components/events/order-summary";
import { api, ApiError, id, when } from "@/lib/api";
import type { EventDetail } from "@/lib/api";
import { useActiveCheckouts } from "@/lib/active-checkouts";
import { useAuth } from "@/lib/auth-context";
import { useResource } from "@/lib/use-resource";
import {
  bookingCents,
  bookingMoney,
  bookingParams,
  holdSeconds,
  readBookingIntent,
  ticketLabel,
} from "@/lib/booking";
import type {
  BookingIntent,
  BookingOrder,
  Holds,
  Inventory,
} from "@/lib/booking";

export function BookingPage() {
  const [checkoutParams] = useSearchParams();
  const { eventId } = useParams();
  const auth = useAuth();
  const event = useResource(`booking-event:${eventId}`, (signal) =>
    api<EventDetail>(`/events/${id(eventId)}`, { signal }),
  );
  const inventory = useResource(`booking-stock:${eventId}`, (signal) =>
    api<Inventory>(`/booking/events/${id(eventId)}/inventory`, { signal }),
  );
  return (
    <div className="container page-section">
      <Link className="back-link" to={`/events/${eventId}`}>
        Back to event
      </Link>
      <div className="section-heading">
        <div>
          <h1>
            {checkoutParams.has("booking_key")
              ? "Review your tickets"
              : "Choose tickets"}
          </h1>
          <p>{event.data?.name ?? "Local ticket booking"}</p>
        </div>
      </div>
      <BookingProgress step={checkoutParams.has("booking_key") ? 2 : 1} />
      {event.data && (
        <p className="booking-context">
          {when(event.data.starts_at, event.data.timezone, event.data.time_tba)}{" "}
          · {event.data.venue.name}
        </p>
      )}
      <RequestState {...event} />
      <RequestState {...inventory} />
      {inventory.data && event.data && (
        <BookingSession
          key={`${eventId}:${auth.token}`}
          eventName={event.data.name}
          inventory={inventory.data}
          reload={inventory.reload}
        />
      )}
    </div>
  );
}

function BookingSession({
  eventName,
  inventory,
  reload,
}: {
  eventName: string;
  inventory: Inventory;
  reload: () => void;
}) {
  const auth = useAuth();
  const active = useActiveCheckouts();
  const [additional, setAdditional] = useState(false);
  const [params, setParams] = useSearchParams();
  let intent: BookingIntent | null = null,
    error = "";
  try {
    if (auth.user) intent = readBookingIntent(params, auth.user.id);
  } catch (e) {
    error = (e as Error).message;
  }
  const intentSearch = intent ? bookingParams(intent).toString() : "";
  useEffect(() => {
    if (intent)
      active.remember({ eventId: inventory.event_id, name: eventName, intent });
  }, [intentSearch, inventory.event_id, eventName, active.remember]);
  function reset() {
    if (intent) active.forget(intent.key);
    setParams({}, { replace: true });
    reload();
  }
  if (!auth.user && params.has("booking_key"))
    return (
      <SignInPrompt description="Sign in to check these holds or recover your booking result. Nothing is confirmed automatically." />
    );
  if (error)
    return (
      <PageState
        title="Check this checkout."
        description={error}
        action={<Button onClick={reset}>Start a new selection</Button>}
      />
    );
  if (intent)
    return (
      <HoldReview
        key={intent.key}
        intent={intent}
        inventory={inventory}
        setIntent={(value) =>
          setParams(bookingParams(value), { replace: true })
        }
        reset={reset}
      />
    );
  if (inventory.booking_state !== "bookable")
    return (
      <PageState
        title={
          inventory.booking_state === "unconfigured"
            ? "Discovery only."
            : "No local tickets available."
        }
        description={
          inventory.booking_state === "unconfigured"
            ? "This event has no configured local booking. Provider listings cannot be purchased as seats here."
            : "The event has started, is unavailable, or has no remaining inventory."
        }
        action={
          <Button variant="outline" onClick={reload}>
            Refresh availability
          </Button>
        }
      />
    );
  if (
    !additional &&
    active.checkouts.some((c) => c.seconds === null || c.seconds > 0)
  )
    return (
      <section className="booking-entry">
        <div>
          <h2>You already have tickets on hold</h2>
          <p>
            Resume your checkout above, or deliberately start another booking.
            Existing holds keep their original expiry.
          </p>
        </div>
        <Button variant="outline" onClick={() => setAdditional(true)}>
          Start another booking
        </Button>
      </section>
    );
  return (
    <SeatPicker
      inventory={inventory}
      reload={reload}
      acquired={(holds) => {
        if (!auth.user) return;
        setParams(
          bookingParams({
            userId: auth.user.id,
            holdIds: holds.holds.map((h) => h.id),
            key: crypto.randomUUID(),
            attempted: false,
          }),
          { replace: true },
        );
      }}
    />
  );
}

function SeatPicker({
  inventory,
  reload,
  acquired,
}: {
  inventory: Inventory;
  reload: () => void;
  acquired: (holds: Holds) => void;
}) {
  const auth = useAuth();
  const [sectionId, setSectionId] = useState(inventory.sections[0]?.section_id);
  const [selected, setSelected] = useState<number[]>([]);
  const [quantity, setQuantity] = useState(1);
  const [pending, setPending] = useState(false),
    [error, setError] = useState(""),
    [uncertain, setUncertain] = useState(false);
  const busy = useRef(false);
  const section = inventory.sections.find((s) => s.section_id === sectionId);
  const maximum = Math.min(
    100,
    inventory.max_tickets_per_user ?? 0,
    section?.available_quantity ?? 0,
  );
  const seats =
    section?.seats.filter((s) => selected.includes(s.ticket_id)) ?? [];
  const changed =
    seats.length !== selected.length ||
    seats.some((s) => s.availability !== "available");
  const count =
    section?.section_type === "assigned" ? selected.length : quantity;
  const total =
    section?.section_type === "assigned"
      ? seats.reduce((sum, s) => sum + bookingCents(s.price), 0)
      : bookingCents(section?.price ?? "0") * quantity;
  async function hold() {
    if (busy.current || !section) return;
    busy.current = true;
    setPending(true);
    setError("");
    try {
      const result = await auth.request<Holds>("/booking/holds", {
        method: "POST",
        body:
          section.section_type === "assigned"
            ? {
                kind: "assigned",
                event_id: inventory.event_id,
                ticket_ids: selected,
              }
            : {
                kind: "ga",
                event_id: inventory.event_id,
                section_id: section.section_id,
                quantity,
              },
      });
      acquired(result);
    } catch (e) {
      const failure = e as ApiError;
      setError(failure.message);
      if (!failure.status || failure.status >= 500) setUncertain(true);
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  return (
    <div className="booking-layout">
      <section className="booking-selection" aria-label="Choose local tickets">
        <h2>Choose your tickets.</h2>
        <p>
          Up to {inventory.max_tickets_per_user} tickets per account for this
          event, including owned tickets and active holds.
        </p>
        {inventory.sections.length > 1 && (
          <label className="booking-field">
            Section
            <select
              value={sectionId}
              onChange={(e) => {
                setSectionId(Number(e.target.value));
                setSelected([]);
                setQuantity(1);
              }}
              disabled={pending || uncertain}
            >
              {inventory.sections.map((s) => (
                <option key={s.section_id} value={s.section_id}>
                  {s.name} ·{" "}
                  {s.section_type === "ga"
                    ? "General admission"
                    : "Assigned seats"}
                </option>
              ))}
            </select>
          </label>
        )}
        {section && (
          <>
            <h3>{section.name}</h3>
            <p>
              {section.available_quantity} available ·{" "}
              {bookingMoney(section.price)} per ticket
            </p>
            {section.section_type === "assigned" ? (
              <>
                <div className="booking-stage">Front of section</div>
                <p className="fine-print">
                  Schematic layout. Identify your seat by its row and number.
                </p>
                <div
                  className="booking-seat-grid"
                  role="group"
                  aria-label={`Seats in ${section.name}`}
                >
                  {section.seats.map((seat) => (
                    <Button
                      key={seat.ticket_id}
                      variant={
                        selected.includes(seat.ticket_id)
                          ? "default"
                          : "outline"
                      }
                      className="booking-seat"
                      aria-label={`Row ${seat.row_number}, seat ${seat.seat_number}, ${seat.availability}, ${bookingMoney(seat.price)}`}
                      aria-pressed={selected.includes(seat.ticket_id)}
                      disabled={
                        pending ||
                        uncertain ||
                        seat.availability !== "available" ||
                        (!selected.includes(seat.ticket_id) &&
                          selected.length >=
                            Math.min(100, inventory.max_tickets_per_user ?? 0))
                      }
                      onClick={() =>
                        setSelected((ids) =>
                          ids.includes(seat.ticket_id)
                            ? ids.filter((n) => n !== seat.ticket_id)
                            : [...ids, seat.ticket_id],
                        )
                      }
                    >
                      <span>
                        {seat.row_number}
                        {seat.seat_number}
                      </span>
                      <small>
                        {selected.includes(seat.ticket_id)
                          ? "Selected"
                          : seat.availability}
                      </small>
                    </Button>
                  ))}
                </div>
              </>
            ) : (
              <label className="booking-field">
                GA quantity
                <select
                  value={quantity}
                  disabled={pending || uncertain || maximum === 0}
                  onChange={(e) => setQuantity(Number(e.target.value))}
                >
                  {Array.from({ length: maximum }, (_, i) => (
                    <option key={i + 1} value={i + 1}>
                      {i + 1} {i ? "tickets" : "ticket"}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </>
        )}
        {changed && (
          <p role="alert">
            Your selection changed. Choose available tickets again.
          </p>
        )}
        <Button
          variant="outline"
          disabled={pending}
          onClick={() => {
            setSelected([]);
            setUncertain(false);
            setError("");
            reload();
          }}
        >
          Refresh availability
        </Button>
      </section>
      <BookingSummary title="Your selection" totalCents={total}>
        <p>
          {count} {count === 1 ? "ticket" : "tickets"} · {section?.name}
        </p>
        <p>
          Selection is an estimate, not a reservation. A successful hold locks
          your quote for five minutes.
        </p>
        {error && <p role="alert">{error}</p>}
        {uncertain && (
          <p role="status">
            The hold outcome is unknown. Any hold created on the server expires
            within five minutes. Refresh availability before making another
            selection.
          </p>
        )}
        {auth.user ? (
          <Button
            disabled={
              pending || uncertain || changed || count < 1 || count > maximum
            }
            onClick={hold}
          >
            {pending ? "Holding…" : "Hold selected tickets"}
          </Button>
        ) : (
          <SignInPrompt description="Sign in to request a hold. You’ll return to this event and choose from current availability." />
        )}
      </BookingSummary>
    </div>
  );
}

function HoldReview({
  intent,
  inventory,
  setIntent,
  reset,
}: {
  intent: BookingIntent;
  inventory: Inventory;
  setIntent: (intent: BookingIntent) => void;
  reset: () => void;
}) {
  const auth = useAuth(),
    navigate = useNavigate();
  const active = useActiveCheckouts();
  const requestStarted = useRef(performance.now());
  const held = useResource(`holds:${intent.holdIds.join(",")}`, (signal) => {
    requestStarted.current = performance.now();
    return auth.request<Holds>(
      `/booking/holds?${intent.holdIds.map((n) => `hold_ids=${n}`).join("&")}`,
      { signal },
    );
  });
  const [elapsed, setElapsed] = useState(0),
    [pending, setPending] = useState(false),
    [error, setError] = useState(""),
    [definitive, setDefinitive] = useState(false);
  const busy = useRef(false);
  useEffect(() => {
    // Subtract the whole request duration so network delay cannot extend the hold.
    const start = requestStarted.current;
    setElapsed(performance.now() - start);
    const timer = setInterval(
      () => setElapsed(performance.now() - start),
      1000,
    );
    return () => clearInterval(timer);
  }, [held.data]);
  useEffect(() => {
    const recheck = () => {
      if (document.visibilityState === "visible" && !busy.current)
        held.reload();
    };
    window.addEventListener("focus", recheck);
    document.addEventListener("visibilitychange", recheck);
    return () => {
      window.removeEventListener("focus", recheck);
      document.removeEventListener("visibilitychange", recheck);
    };
  }, [intent.key]);
  const seconds = held.data ? holdSeconds(held.data, elapsed) : 0;
  const resale =
    held.data?.holds.length === 1 && held.data.holds[0].resale_id !== null;
  const bookable =
    inventory.booking_state === "bookable" ||
    (resale && inventory.reason === "inventory_empty");
  const matches =
    !held.data ||
    (held.data.holds.length === intent.holdIds.length &&
      held.data.holds.every((h) => h.event_id === inventory.event_id) &&
      (resale || held.data.holds.every((h) => h.resale_id === null)));
  const recover = intent.attempted && !definitive;
  const blockedRead =
    held.error instanceof ApiError &&
    [401, 403, 404, 422].includes(held.error.status);
  async function confirm() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError("");
    setIntent({ ...intent, attempted: true });
    try {
      const order = await auth.request<BookingOrder>("/booking/orders", {
        method: "POST",
        headers: { "Idempotency-Key": intent.key },
        body: { hold_ids: intent.holdIds, payment_method: "simulated" },
      });
      active.forget(intent.key);
      navigate(`/bookings/${id(order.id)}`, { replace: true });
    } catch (e) {
      const failure = e as ApiError;
      setError(failure.message);
      setDefinitive(failure.status >= 400 && failure.status < 500);
      held.reload();
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  async function release() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError("");
    try {
      const released = await auth.request<Holds>("/booking/holds/release", {
        method: "POST",
        body: { hold_ids: intent.holdIds },
      });
      active.forget(intent.key);
      if (released.holds.some((h) => h.resale_id !== null))
        navigate(`/resale?event_id=${inventory.event_id}`);
      else reset();
    } catch (e) {
      setError((e as Error).message);
      held.reload();
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  return (
    <div className="booking-layout">
      <section className="booking-selection">
        <h2>
          {recover
            ? "Check your booking result."
            : seconds > 0
              ? "These tickets are on hold."
              : "Check your hold."}
        </h2>
        <RequestState {...held} />
        {!matches && (
          <p role="alert">
            These holds belong to another event. Return to the original checkout
            or start a new selection.
          </p>
        )}
        {held.data && matches && (
          <>
            <p
              className="booking-clock"
              role="timer"
              aria-label="Hold time remaining"
            >
              {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
            </p>
            <p>
              {seconds > 0
                ? "Your tickets are held until the countdown ends. You can resume checkout from any page."
                : "These holds are no longer active. A previous confirmation may still have completed."}
            </p>
            <ul className="booking-lines">
              {held.data.holds.map((h) => (
                <li key={h.id}>
                  <span>
                    {ticketLabel(inventory, h.ticket_id, h.section_id)}
                    <small>
                      Ticket {h.ticket_id} · {h.status}
                    </small>
                  </span>
                  <strong>{bookingMoney(h.quoted_price)}</strong>
                </li>
              ))}
            </ul>
          </>
        )}
        {recover && (
          <p role="status">
            A confirmation was submitted. Recover its recorded result using the
            same request, even if the hold has since expired. Nothing is
            purchased automatically on reload.
          </p>
        )}
        <Button variant="outline" disabled={pending} onClick={held.reload}>
          Check hold status
        </Button>
      </section>
      <BookingSummary
        title="Held quote"
        totalCents={held.data?.holds.reduce(
          (sum, h) => sum + bookingCents(h.quoted_price),
          0,
        )}
      >
        <p>No card details. Simulated payment only.</p>
        {!held.data && (
          <p>
            The quote could not be loaded. Recovering a previous request returns
            the amount recorded by the server.
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        <Button
          onClick={confirm}
          disabled={
            pending ||
            !matches ||
            blockedRead ||
            definitive ||
            (!recover && !bookable) ||
            (!recover && (held.loading || seconds <= 0))
          }
        >
          {pending
            ? "Checking…"
            : recover
              ? "Recover booking result"
              : "Confirm simulated booking"}
        </Button>
        {!bookable && (
          <p role="status">
            This event is not available for a new booking. You can still recover
            a previously submitted confirmation or release your holds.
          </p>
        )}
        {(!intent.attempted || definitive) && (
          <Button
            variant="outline"
            disabled={pending || !matches || blockedRead}
            onClick={release}
          >
            Release holds and choose again
          </Button>
        )}
        {definitive && (
          <p>
            The server rejected this confirmation. Release remaining holds and
            choose fresh inventory; seats and prices will not be substituted.
          </p>
        )}
        {blockedRead && (
          <Button variant="outline" onClick={reset}>
            Start a new selection
          </Button>
        )}
        <Link to="/my-tickets">Check My Tickets and booking history</Link>
      </BookingSummary>
    </div>
  );
}
