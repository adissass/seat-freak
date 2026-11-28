import { useRef, useState } from "react";
import {
  Link,
  Navigate,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { Button } from "@/components/ui/button";
import { PageState } from "@/components/page-state";
import {
  RequestState,
  SignInPrompt,
  useWatchlist,
} from "@/components/api-common";
import { useAuth } from "@/lib/auth-context";
import { api, id, money, when, safeReturn } from "@/lib/api";
import type { Order, PriceAlert } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { EventTile, MovieTile, upcoming } from "./api-catalog";

export function LoginPage({ register = false }: { register?: boolean }) {
  const auth = useAuth(),
    navigate = useNavigate();
  const [params] = useSearchParams();
  const destination = safeReturn(params.get("returnTo"));
  const [error, setError] = useState(""),
    [pending, setPending] = useState(false),
    [registered, setRegistered] = useState(false);
  const busy = useRef(false);
  if (auth.user) return <Navigate to={destination} replace />;
  return (
    <div className="container page-section">
      <section className="account-form">
        <h1>{register ? "Join the lineup." : "Good to see you."}</h1>
        <p>
          {register
            ? "Create an account to save events, movies, and price alerts."
            : "Sign in to keep your plans in one place."}
        </p>
        {registered ? (
          <PageState
            title="Your account is ready."
            description="Sign in with the email and password you just chose."
            action={
              <Button
                role="link"
                nativeButton={false}
                render={
                  <Link
                    to={`/login?returnTo=${encodeURIComponent(destination)}`}
                  />
                }
              >
                Sign in
              </Button>
            }
          />
        ) : (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (busy.current) return;
              const form = new FormData(e.currentTarget);
              busy.current = true;
              setPending(true);
              setError("");
              try {
                const email = String(form.get("email")),
                  password = String(form.get("password"));
                if (register) {
                  if (new TextEncoder().encode(password).length > 72)
                    throw new Error("Password must be at most 72 bytes.");
                  await api("/auth/register", {
                    method: "POST",
                    body: {
                      email,
                      password,
                      display_name: String(form.get("name")),
                    },
                  });
                  setRegistered(true);
                } else {
                  await auth.login(email, password);
                  navigate(destination, { replace: true });
                }
              } catch (e) {
                setError((e as Error).message);
              } finally {
                busy.current = false;
                setPending(false);
              }
            }}
          >
            {register && (
              <label>
                Your name
                <input
                  name="name"
                  autoComplete="name"
                  required
                  maxLength={100}
                />
              </label>
            )}
            <label>
              Email
              <input name="email" type="email" autoComplete="email" required />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                autoComplete={register ? "new-password" : "current-password"}
                required
                minLength={register ? 8 : 1}
              />
            </label>
            {register && (
              <p className="fine-print">
                Use at least 8 characters and no more than 72 bytes.
              </p>
            )}
            {error && (
              <p role="alert" className="form-error">
                {error}
              </p>
            )}
            <Button type="submit" disabled={pending || auth.checking}>
              {pending
                ? "Please wait…"
                : register
                  ? "Create account"
                  : "Sign in"}
            </Button>
            <Link
              to={`${register ? "/login" : "/register"}?returnTo=${encodeURIComponent(destination)}`}
            >
              {register
                ? "Already have an account? Sign in"
                : "New here? Create an account"}
            </Link>
          </form>
        )}
      </section>
    </div>
  );
}
export function SavedPage() {
  const auth = useAuth(),
    saved = useWatchlist();
  const [error, setError] = useState(""),
    [pending, setPending] = useState<number | null>(null);
  const busy = useRef(false);
  if (!auth.user)
    return (
      <div className="container page-section">
        <SignInPrompt />
      </div>
    );
  return (
    <div className="container page-section">
      <div className="section-heading">
        <div>
          <h1>Your saved lineup.</h1>
          <p>Events and movies saved to your account.</p>
        </div>
      </div>
      <RequestState {...saved} />
      {error && <p role="alert">{error}</p>}
      {saved.data?.length === 0 && (
        <PageState
          title="Nothing saved. Yet."
          description="Open an event or movie and choose Save."
          action={
            <Button role="link" nativeButton={false} render={<Link to="/movies" />}>
              Browse movies
            </Button>
          }
        />
      )}
      <div className="events-grid">
        {saved.items.map((item) => (
          <div key={`${item.item_type}:${item.id}`}>
            {item.event ? (
              <EventTile event={item.event} />
            ) : item.movie ? (
              <MovieTile movie={item.movie} />
            ) : null}
            <Button
              className="movie-details-link"
              variant="outline"
              disabled={pending !== null}
              onClick={async () => {
                if (busy.current) return;
                busy.current = true;
                setPending(item.id);
                setError("");
                try {
                  await auth.request(`/watchlist/${id(item.id)}`, {
                    method: "DELETE",
                  });
                  saved.reload();
                } catch (e) {
                  setError((e as Error).message);
                  saved.reload();
                } finally {
                  busy.current = false;
                  setPending(null);
                }
              }}
            >
              {pending === item.id ? "Removing…" : "Remove saved item"}
            </Button>
          </div>
        ))}
      </div>
    </div>
  );
}
export function OrdersPage() {
  const auth = useAuth();
  return (
    <div className="container page-section">
      {auth.user ? <OrdersContent key={auth.token} /> : <SignInPrompt />}
    </div>
  );
}
function OrdersContent() {
  const auth = useAuth();
  const orders = useResource<Order[]>(`orders:${auth.token}`, (signal) =>
    auth.request("/orders", { signal }),
  );
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const busy = useRef(false);
  return (
    <>
      <div className="section-heading">
        <div>
          <h1>Your simulated orders.</h1>
          <p>Saved to your account. No payments or real tickets.</p>
        </div>
      </div>
      <RequestState {...orders} />
      {error && <p role="alert">{error}</p>}
      {orders.data?.length === 0 && (
        <PageState
          title="No orders yet."
          description="Choose an event or movie showing to try simulated checkout."
        />
      )}
      {orders.data?.map((order) => (
        <article className="account-row" key={order.id}>
          <div>
            <h2>{order.item_name}</h2>
            <p>{when(order.starts_at, order.timezone, order.time_tba)}</p>
            <p>
              {order.quantity} tickets ·{" "}
              {money(order.total_price, order.currency)} · {order.status}
            </p>
          </div>
          <div className="inline-action">
            <Button
              role="link"
              variant="outline"
              nativeButton={false}
              render={<Link to={`/orders/${id(order.id)}`} />}
            >
              View receipt
            </Button>
            {order.status === "confirmed" &&
              upcoming(order.starts_at, order.timezone, order.time_tba) && (
                <Button
                  disabled={pending}
                  variant="outline"
                  onClick={async () => {
                    if (busy.current) return;
                    busy.current = true;
                    setPending(true);
                    setError("");
                    try {
                      await auth.request(`/orders/${id(order.id)}/cancel`, {
                        method: "POST",
                      });
                      orders.reload();
                    } catch (e) {
                      setError((e as Error).message);
                      orders.reload();
                    } finally {
                      busy.current = false;
                      setPending(false);
                    }
                  }}
                >
                  Cancel simulated order
                </Button>
              )}
          </div>
        </article>
      ))}
    </>
  );
}
export function ReceiptPage() {
  const auth = useAuth(),
    { orderId } = useParams();
  return (
    <div className="container page-section confirmation-page">
      {auth.user ? (
        <ReceiptContent key={`${auth.token}:${orderId}`} orderId={orderId} />
      ) : (
        <SignInPrompt />
      )}
    </div>
  );
}
function ReceiptContent({ orderId }: { orderId?: string }) {
  const auth = useAuth();
  const result = useResource(
    `receipt:${auth.token}:${orderId}`,
    async (signal) => {
      const target = id(orderId);
      return (
        (await auth.request<Order[]>("/orders", { signal })).find(
          (order) => order.id === target,
        ) ?? null
      );
    },
  );
  return (
    <>
      <Link className="back-link" to="/orders">
        All orders
      </Link>
      <RequestState {...result} />
      {result.data === null && (
        <PageState
          title="Receipt not found."
          description="This order is unavailable or belongs to another account."
        />
      )}
      {result.data && (
        <>
          <div className="confirmation-heading">
            <h1>Your simulated receipt.</h1>
            <p>
              Order #{result.data.id} · {result.data.status}
            </p>
          </div>
          <section
            className="admission-receipt"
            aria-label="Simulated order receipt"
          >
            <div>
              <h2>{result.data.item_name}</h2>
              <p>
                {when(
                  result.data.starts_at,
                  result.data.timezone,
                  result.data.time_tba,
                )}
              </p>
              <dl>
                <div>
                  <dt>Seller</dt>
                  <dd>{result.data.source}</dd>
                </div>
                <div>
                  <dt>Tickets</dt>
                  <dd>
                    {result.data.quantity} ×{" "}
                    {money(result.data.unit_price, result.data.currency)}
                  </dd>
                </div>
                <div>
                  <dt>Simulated total</dt>
                  <dd className="price">
                    {money(result.data.total_price, result.data.currency)}
                  </dd>
                </div>
              </dl>
            </div>
            <div className="receipt-stub">
              <span>SEAT FREAK</span>
              <strong>SF—{result.data.id}</strong>
              <p>Not valid for admission</p>
            </div>
          </section>
          <p className="fine-print">
            No payment was taken. No tickets were reserved or issued.
          </p>
        </>
      )}
    </>
  );
}
export function AlertsPage() {
  const auth = useAuth();
  return (
    <div className="container page-section">
      {auth.user ? <AlertsContent key={auth.token} /> : <SignInPrompt />}
    </div>
  );
}
function AlertsContent() {
  const auth = useAuth();
  const alerts = useResource<PriceAlert[]>(`alerts:${auth.token}`, (signal) =>
    auth.request("/alerts", { signal }),
  );
  const [error, setError] = useState(""),
    [pending, setPending] = useState(false);
  const busy = useRef(false);
  async function change(
    alertId: number,
    action: "pause" | "resume" | "reset" | "delete",
  ) {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError("");
    try {
      await auth.request(
        `/alerts/${id(alertId)}${action === "delete" ? "" : `/${action}`}`,
        { method: action === "delete" ? "DELETE" : "POST" },
      );
      alerts.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  return (
    <>
      <div className="section-heading">
        <div>
          <h1>Provider-price alerts</h1>
          <p>
            Set a target on an event or movie detail page. A past match records
            what the app observed at that time. Check the detail page for
            current offers. Alerts do not reserve local seats, report local
            stock, or grant ticket ownership.
          </p>
        </div>
      </div>
      <RequestState {...alerts} />
      {error && <p role="alert">{error}</p>}
      {alerts.data?.length === 0 && (
        <PageState
          title="No price alerts yet."
          description="Open an event or movie and set your target price."
        />
      )}
      {alerts.data?.map((alert) => (
        <article key={alert.id} className="account-row">
          <div>
            <h2>{alert.item_name}</h2>
            <p>
              Target: {money(alert.target_price, alert.currency)} ·{" "}
              {alert.is_active ? "Active" : "Paused"}
            </p>
            {alert.triggered_at && (
              <p>
                Previously matched{" "}
                {alert.triggered_price
                  ? money(
                      alert.triggered_price.min_price,
                      alert.triggered_price.currency,
                    )
                  : "a stored price"}{" "}
                on {new Date(alert.triggered_at).toLocaleString()}
                {["seed", "demo-seller-a", "demo-seller-b"].includes(
                  alert.triggered_price?.source ?? "",
                ) && " · Illustrative seed estimate"}
              </p>
            )}
          </div>
          <div className="inline-action">
            <Button
              variant="outline"
              disabled={pending}
              onClick={() =>
                change(alert.id, alert.is_active ? "pause" : "resume")
              }
            >
              {alert.is_active ? "Pause" : "Resume"}
            </Button>
            {alert.triggered_at && (
              <Button
                variant="outline"
                disabled={pending}
                onClick={() => change(alert.id, "reset")}
              >
                Reset alert
              </Button>
            )}
            <Button
              variant="outline"
              disabled={pending}
              onClick={() => change(alert.id, "delete")}
            >
              Delete alert
            </Button>
          </div>
        </article>
      ))}
    </>
  );
}
