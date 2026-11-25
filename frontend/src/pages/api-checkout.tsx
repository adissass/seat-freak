import { useRef, useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { Button } from "@/components/ui/button";
import { PageState } from "@/components/page-state";
import { RequestState, SignInPrompt } from "@/components/api-common";
import { useAuth } from "@/lib/auth-context";
import { api, ApiError, cents, id, money, query, when } from "@/lib/api";
import type { Order, Price, Showtime } from "@/lib/api";
import {
  createOrderIntent,
  readOrderIntent,
  withOrderIntent,
} from "@/lib/order-intent";
import type { OrderIntent } from "@/lib/order-intent";
import { useResource } from "@/lib/use-resource";
import { eventOffers, upcoming } from "./api-catalog";

export function ApiCheckoutPage({ movie = false }: { movie?: boolean }) {
  const auth = useAuth(),
    { itemId } = useParams();
  const [params] = useSearchParams();
  return (
    <div className="container page-section">
      {auth.user ? (
        <CheckoutContent
          key={`${auth.token}:${movie}:${itemId}:${params.get("listing")}:${params.get("day")}`}
          movie={movie}
          itemId={itemId}
        />
      ) : (
        <SignInPrompt />
      )}
    </div>
  );
}
type Selection = {
  price: Price;
  name: string;
  starts: string;
  timezone: string | null;
  tba: boolean;
};
function CheckoutContent({
  movie,
  itemId,
}: {
  movie: boolean;
  itemId?: string;
}) {
  const auth = useAuth(),
    navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const listingId = params.get("listing"),
    day = params.get("day");
  let intent: OrderIntent | null = null,
    intentError = "";
  try {
    intent = readOrderIntent(params, auth.user!.id, Number(listingId));
  } catch (error) {
    intentError = (error as Error).message;
  }
  const [quantity, setQuantity] = useState(intent?.quantity ?? 1);
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const [blocked, setBlocked] = useState(false),
    [uncertain, setUncertain] = useState(false);
  const submitting = useRef(false);
  const comparison = `/${movie ? "movies" : "events"}/${itemId}${movie && day ? query({ day }) : ""}`;
  const selected = useResource<Selection | null>(
    `checkout:${movie}:${itemId}:${listingId}:${day}`,
    async (signal) => {
      const target = id(itemId),
        listing = id(listingId ?? undefined);
      if (movie) {
        const shows = await api<Showtime[]>(
          `/movies/${target}/showtimes${query({ day: day ?? "", limit: 200 })}`,
          { signal },
        );
        const show = shows.find(
          (s) =>
            s.price?.listing_id === listing &&
            upcoming(s.starts_at, s.timezone, false),
        );
        return show?.price
          ? {
              price: show.price,
              name: `${show.movie_title} @ ${show.theater.name} (${show.format})`,
              starts: show.starts_at,
              timezone: show.timezone,
              tba: false,
            }
          : null;
      }
      const { event, offers } = await eventOffers(target, signal);
      const price = offers.find((p) => p.listing_id === listing);
      return price
        ? {
            price,
            name: event.name,
            starts: event.starts_at,
            timezone: event.timezone,
            tba: event.time_tba,
          }
        : null;
    },
  );
  async function submit() {
    if (
      submitting.current ||
      blocked ||
      intentError ||
      (!intent && !selected.data)
    )
      return;
    submitting.current = true;
    setPending(true);
    setError("");
    try {
      const attempt =
        intent ??
        createOrderIntent(
          auth.user!.id,
          id(selected.data!.price.listing_id),
          quantity,
        );
      if (!intent) {
        // Persist the non-secret request identity in this history entry BEFORE POST.
        // Refresh/back work even when sessionStorage is unavailable. No POST occurs on mount.
        setParams(withOrderIntent(params, attempt), { replace: true });
      }
      const order = await auth.request<Order>("/orders", {
        method: "POST",
        headers: { "Idempotency-Key": attempt.key },
        body: { listing_id: attempt.listingId, quantity: attempt.quantity },
      });
      navigate(`/orders/${id(order.id)}`, { replace: true });
    } catch (e) {
      const failure = e as Error;
      const retryable =
        !(failure instanceof ApiError) ||
        failure.status === 0 ||
        failure.status >= 500;
      setError(failure.message);
      setBlocked(!retryable);
      setUncertain(retryable);
      // Keep the original key/body after uncertain results. Replays remain valid
      // even when availability or price changed since the original submission.
    } finally {
      submitting.current = false;
      setPending(false);
    }
  }
  function startAnother() {
    if (submitting.current) return;
    setParams(withOrderIntent(params, null), { replace: true });
    setError("");
    setBlocked(false);
    setUncertain(false);
    setQuantity(1);
    selected.reload();
  }
  const selection = selected.data;
  return (
    <>
      <Link className="back-link" to={comparison}>
        Back to comparison
      </Link>
      <div className="section-heading">
        <div>
          <h1>One good night, coming up.</h1>
          <p>Review your selection. This checkout is a simulation.</p>
        </div>
      </div>
      {intentError ? (
        <PageState
          title="Check your previous submission."
          description={intentError}
          action={
            <Button role="link" nativeButton={false} render={<Link to={comparison} />}>
              Return to comparison
            </Button>
          }
        />
      ) : intent ? (
        <section
          className="order-summary"
          aria-label="Previous order submission"
        >
          <h2>Recover your previous submission.</h2>
          <p>
            {intent.quantity} {intent.quantity === 1 ? "ticket" : "tickets"}.
            Retrying recovers this purchase without creating a duplicate.
          </p>
          <p>
            If the order was already saved, you’ll get its original receipt and
            current status. A changed or unavailable offer does not prevent
            recovery of an existing order.
          </p>
          {error && (
            <div role="alert" className="form-error">
              <p>{error}</p>
              <p>
                {uncertain
                  ? "The result is uncertain. You can safely retry the same submission or check your orders."
                  : "This submission could not be completed. Return to comparison and select an offer again."}
              </p>
            </div>
          )}
          <div className="inline-action">
            <Button disabled={pending || blocked} onClick={submit}>
              {pending ? "Saving order…" : "Retry same order"}
            </Button>
            <Button
              role="link"
              variant="outline"
              nativeButton={false}
              render={<Link to="/orders" />}
            >
              Check my orders
            </Button>
          </div>
          <p className="catalog-note">
            Want a separate purchase? Check your orders first, then explicitly
            start another order.
          </p>
          <Button variant="outline" disabled={pending} onClick={startAnother}>
            Start another order
          </Button>
        </section>
      ) : (
        <>
          <RequestState {...selected} />
          {selection === null && (
            <PageState
              title="Choose a current offer."
              description="This price may have changed or become unavailable. Return to comparison and choose again."
              action={
                <Button role="link" nativeButton={false} render={<Link to={comparison} />}>
                  Compare again
                </Button>
              }
            />
          )}
          {selection && (
            <div className="checkout-layout">
              <section>
                <h2>{selection.name}</h2>
                <p>
                  {when(selection.starts, selection.timezone, selection.tba)}
                </p>
                <p className="catalog-note">
                  No payment, reservation, or real ticket purchase. Confirming
                  stores a simulated order in your account.
                </p>
                <label className="checkout-quantity">
                  Ticket quantity
                  <select
                    value={quantity}
                    disabled={pending}
                    onChange={(e) => setQuantity(Number(e.target.value))}
                  >
                    {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                </label>
              </section>
              <section className="order-summary" aria-label="Order summary">
                <h2>Order summary</h2>
                <dl>
                  <div>
                    <dt>Seller</dt>
                    <dd>{selection.price.source}</dd>
                  </div>
                  <div>
                    <dt>
                      {quantity} ×{" "}
                      {money(
                        selection.price.min_price,
                        selection.price.currency,
                      )}
                    </dt>
                    <dd>
                      {money(
                        (cents(selection.price.min_price) * quantity) / 100,
                        selection.price.currency,
                      )}
                    </dd>
                  </div>
                </dl>
                <div className="summary-total">
                  <span>Simulated total</span>
                  <span className="price">
                    {money(
                      (cents(selection.price.min_price) * quantity) / 100,
                      selection.price.currency,
                    )}
                  </span>
                </div>
                {selection.price.source === "seed" && (
                  <p className="fine-print">Illustrative seed estimate.</p>
                )}
                {selection.price.currency !== "USD" ? (
                  <p>Checkout currently supports USD only.</p>
                ) : (
                  <Button
                    className="w-full"
                    disabled={pending}
                    onClick={submit}
                  >
                    {pending ? "Saving order…" : "Confirm simulated order"}
                  </Button>
                )}
                {error && (
                  <p className="form-error" role="alert">
                    {error}
                  </p>
                )}
                <p className="fine-print">
                  No charge. No tickets issued. Final totals are stored by the
                  server.
                </p>
              </section>
            </div>
          )}
        </>
      )}
    </>
  );
}
