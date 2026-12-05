import { useRef, useState } from "react";
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { RequestState, SignInPrompt } from "@/components/api-common";
import { api, ApiError, id, when } from "@/lib/api";
import type { EventDetail, Page } from "@/lib/api";
import type { Holds, Inventory, OwnedTicket, ResaleOffer } from "@/lib/booking";
import { bookingMoney, bookingParams, ticketLabel } from "@/lib/booking";
import { useActiveCheckouts } from "@/lib/active-checkouts";
import { useAuth } from "@/lib/auth-context";
import { useResource } from "@/lib/use-resource";

export function ResalePage({ mine = false }: { mine?: boolean }) {
  const auth = useAuth();
  return (
    <div className="container page-section">
      <div className="section-heading flex-wrap">
        <div>
          <h1>{mine ? "Your resale listings." : "Another way in."}</h1>
          <p>
            {mine
              ? "Manage your offers and transfer history."
              : "Browse tickets listed by their owners. Same ticket, new owner, simulated payment."}
          </p>
        </div>
        <Link to={mine ? "/resale" : "/resale/mine"}>
          {mine ? "Browse resale tickets" : "Manage my listings"}
        </Link>
      </div>
      {mine && !auth.user ? (
        <SignInPrompt />
      ) : (
        <ResaleList key={`${mine}:${auth.token}`} mine={mine} />
      )}
    </div>
  );
}
function ResaleList({ mine }: { mine: boolean }) {
  const auth = useAuth(),
    [params, setParams] = useSearchParams();
  const rawOffset = Number(params.get("offset") ?? 0);
  const offset =
    Number.isSafeInteger(rawOffset) && rawOffset >= 0 && rawOffset <= 1000000
      ? rawOffset
      : 0;
  const eventId = params.get("event_id");
  const offers = useResource(`resales:${mine}:${params}`, (signal) => {
    const filter = !mine && eventId ? `&event_id=${id(eventId)}` : "";
    const path = `/booking/resales${mine ? "/mine" : ""}?limit=20&offset=${offset}${filter}`;
    return mine
      ? auth.request<Page<ResaleOffer>>(path, { signal })
      : api<Page<ResaleOffer>>(path, { signal });
  });
  return (
    <>
      {!mine && eventId && (
        <p>
          Filtered to this event. <Link to="/resale">Show all events</Link>
        </p>
      )}
      <Button variant="outline" onClick={offers.reload}>
        Refresh listings
      </Button>
      <RequestState {...offers} />
      {offers.data?.items.length === 0 && (
        <p role="status">
          {mine
            ? "You have no resale listings yet. List an eligible owned ticket from My Tickets."
            : "No resale tickets available. Held, sold, cancelled and ineligible offers are not listed."}
        </p>
      )}
      <div className="booking-ticket-grid">
        {offers.data?.items.map((offer) => (
          <ResaleCard
            key={offer.id}
            offer={offer}
            mine={mine}
            reload={offers.reload}
          />
        ))}
      </div>
      {offers.data && (
        <nav className="pagination" aria-label="Resale pages">
          <Button
            variant="outline"
            disabled={offset === 0}
            onClick={() =>
              setParams((p) => {
                p.set("offset", String(Math.max(0, offset - 20)));
                return p;
              })
            }
          >
            Previous offers
          </Button>
          <span>Page {Math.floor(offset / 20) + 1}</span>
          <Button
            variant="outline"
            disabled={offset + 20 >= offers.data.total}
            onClick={() =>
              setParams((p) => {
                p.set("offset", String(offset + 20));
                return p;
              })
            }
          >
            Next offers
          </Button>
        </nav>
      )}
    </>
  );
}
function ResaleCard({
  offer,
  mine,
  reload,
}: {
  offer: ResaleOffer;
  mine: boolean;
  reload: () => void;
}) {
  const auth = useAuth(),
    navigate = useNavigate(),
    location = useLocation();
  const active = useActiveCheckouts();
  const [additional, setAdditional] = useState(false);
  const metadata = useResource(
    `resale-event:${offer.event_id}`,
    async (signal) => {
      const [event, stock] = await Promise.all([
        api<EventDetail>(`/events/${id(offer.event_id)}`, { signal }),
        api<Inventory>(`/booking/events/${id(offer.event_id)}/inventory`, {
          signal,
        }),
      ]);
      return { event, stock };
    },
  );
  const [pending, setPending] = useState(false),
    [error, setError] = useState(""),
    [uncertain, setUncertain] = useState(false);
  const busy = useRef(false);
  async function mutate(price?: string) {
    if (busy.current) return;
    if (
      !mine &&
      !additional &&
      active.checkouts.some((c) => c.seconds === null || c.seconds > 0)
    ) {
      setAdditional(true);
      return;
    }
    busy.current = true;
    setPending(true);
    setError("");
    try {
      if (mine) {
        await auth.request(
          `/booking/resales/${offer.id}${price === undefined ? "/cancel" : ""}`,
          {
            method: price === undefined ? "POST" : "PATCH",
            ...(price === undefined ? {} : { body: { price } }),
          },
        );
        reload();
      } else {
        const held = await auth.request<Holds>("/booking/holds", {
          method: "POST",
          body: { kind: "resale", resale_id: offer.id },
        });
        navigate(
          `/book/events/${id(held.holds[0].event_id)}?${bookingParams({ userId: auth.user!.id, holdIds: held.holds.map((h) => h.id), key: crypto.randomUUID(), attempted: false })}`,
        );
      }
    } catch (e) {
      setError((e as Error).message);
      if (
        !mine &&
        (!(e instanceof ApiError) || e.status === 0 || e.status >= 500)
      )
        setUncertain(true);
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  return (
    <article className="owned-ticket">
      {additional && (
        <p role="status">
          You already have a checkout in progress. Holding this offer starts
          another booking; your earlier hold stays active.
        </p>
      )}
      <p className="fine-print">Owner resale · {offer.status}</p>
      <h2>
        <Link to={`/events/${offer.event_id}`}>
          {metadata.data?.event.name ?? "Event details"}
        </Link>
      </h2>
      <RequestState {...metadata} />
      {metadata.data && (
        <p>
          {when(
            metadata.data.event.starts_at,
            metadata.data.event.timezone,
            metadata.data.event.time_tba,
          )}
          <br />
          {metadata.data.event.venue.name}
        </p>
      )}
      <p>
        {ticketLabel(metadata.data?.stock, offer.ticket_id, offer.section_id)}
      </p>
      <p className="price">{bookingMoney(offer.price)}</p>
      <p className="fine-print">
        Simulated transfer of this ticket. No real charge, payout or admission.
      </p>
      {error && <p role="alert">{error}</p>}
      {uncertain && (
        <p role="status">
          Hold outcome unknown. Any server hold expires within five minutes.
          Refresh listings before choosing again.
        </p>
      )}
      {mine ? (
        offer.status === "active" && (
          <form
            className="booking-actions"
            onSubmit={(e) => {
              e.preventDefault();
              void mutate(String(new FormData(e.currentTarget).get("price")));
            }}
          >
            <label>
              Resale price for offer #{offer.id}
              <Input
                name="price"
                aria-label={`Resale price for offer #${offer.id}`}
                type="number"
                min="0.01"
                max="99999999.99"
                step="0.01"
                required
                defaultValue={offer.price}
                disabled={pending}
              />
            </label>
            <Button type="submit" disabled={pending}>
              Update price
            </Button>
            <Button
              variant="outline"
              type="button"
              disabled={pending}
              onClick={() => void mutate()}
            >
              Cancel listing
            </Button>
          </form>
        )
      ) : auth.user?.id === offer.seller_id ? (
        <Link to="/resale/mine">Manage your offer</Link>
      ) : auth.user ? (
        <Button disabled={pending || uncertain} onClick={() => void mutate()}>
          {pending
            ? "Holding…"
            : additional
              ? "Start another booking with this offer"
              : "Hold resale ticket"}
        </Button>
      ) : (
        <Link
          to={`/login?returnTo=${encodeURIComponent(location.pathname + location.search)}`}
        >
          Sign in to hold this ticket
        </Link>
      )}
    </article>
  );
}

export function ListForResale({ ticket }: { ticket: OwnedTicket }) {
  const auth = useAuth(),
    navigate = useNavigate();
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const busy = useRef(false);
  if (
    ticket.status !== "sold" ||
    !ticket.resale_enabled ||
    Date.parse(ticket.starts_at) <= Date.now()
  )
    return null;
  return (
    <form
      className="booking-actions"
      aria-label={`List ticket ${ticket.id} for resale`}
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy.current) return;
        busy.current = true;
        setPending(true);
        setError("");
        const price = String(new FormData(e.currentTarget).get("price"));
        try {
          await auth.request<ResaleOffer>("/booking/resales", {
            method: "POST",
            body: { ticket_id: ticket.id, price },
          });
          navigate("/resale/mine");
        } catch (e) {
          setError((e as Error).message);
        } finally {
          busy.current = false;
          setPending(false);
        }
      }}
    >
      <label>
        Resale price for ticket #{ticket.id}
        <Input
          name="price"
          aria-label={`Resale price for ticket #${ticket.id}`}
          type="number"
          min="0.01"
          max="99999999.99"
          step="0.01"
          required
          disabled={pending}
        />
      </label>
      <Button variant="outline" disabled={pending} type="submit">
        List for resale
      </Button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
