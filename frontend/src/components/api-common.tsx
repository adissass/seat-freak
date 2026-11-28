import { createContext, useContext, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { Bookmark, BookmarkCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageState } from "@/components/page-state";
import { useAuth } from "@/lib/auth-context";
import { useResource } from "@/lib/use-resource";
import { ApiError, id, money } from "@/lib/api";
import type { Price, PriceAlert, SavedItem } from "@/lib/api";

export function RequestState({
  loading,
  error,
  reload,
}: {
  loading: boolean;
  error?: Error;
  reload: () => void;
}) {
  if (loading)
    return (
      <p role="status" className="connection-state">
        Loading…
      </p>
    );
  if (error)
    return (
      <div role="alert">
        <PageState
          title="We couldn’t load this."
          description={error.message}
          action={<Button onClick={reload}>Try again</Button>}
        />
      </div>
    );
  return null;
}
export function SignInPrompt({
  description = "Sign in to save items, set price alerts, and keep your simulated orders.",
}: {
  description?: string;
}) {
  const { checking } = useAuth();
  const { pathname, search } = useLocation();
  if (checking) return <p role="status">Checking your account…</p>;
  return (
    <PageState
      title="Make it your night."
      description={description}
      action={
        <Button
          role="link"
          nativeButton={false}
          render={
            <Link
              to={`/login?returnTo=${encodeURIComponent(pathname + search)}`}
            />
          }
        >
          Sign in
        </Button>
      }
    />
  );
}

type Watchlist = ReturnType<typeof useWatchlistState>;
const WatchlistContext = createContext<Watchlist | null>(null);
function useWatchlistState() {
  const auth = useAuth();
  const resource = useResource<SavedItem[]>(auth.token, (signal) =>
    auth.request("/watchlist", { signal }),
  );
  return { ...resource, items: resource.data ?? [] };
}
export function WatchlistProvider({ children }: { children: ReactNode }) {
  const state = useWatchlistState();
  return (
    <WatchlistContext.Provider value={state}>
      {children}
    </WatchlistContext.Provider>
  );
}
export function useWatchlist() {
  const context = useContext(WatchlistContext);
  if (!context) throw new Error("WatchlistProvider is required");
  return context;
}
export function SaveItemButton({
  kind,
  itemId,
  itemName,
}: {
  kind: "event" | "movie";
  itemId: number;
  itemName?: string;
}) {
  const auth = useAuth(),
    saved = useWatchlist();
  const location = useLocation();
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const busy = useRef(false);
  const item = saved.items.find((s) =>
    kind === "event" ? s.event?.id === itemId : s.movie?.id === itemId,
  );
  const Icon = item ? BookmarkCheck : Bookmark;
  async function toggle() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError("");
    try {
      if (item)
        await auth.request(`/watchlist/${id(item.id)}`, { method: "DELETE" });
      else
        await auth.request("/watchlist", {
          method: "POST",
          body: { [`${kind}_id`]: id(itemId) },
        });
      saved.reload();
    } catch (e) {
      setError((e as Error).message);
      saved.reload();
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  if (!auth.user)
    return (
      <Button
        role="link"
        variant="outline"
        aria-label={itemName ? `Sign in to save ${itemName}` : undefined}
        nativeButton={false}
        render={
          <Link
            to={`/login?returnTo=${encodeURIComponent(location.pathname + location.search)}`}
          />
        }
      >
        <Bookmark aria-hidden="true" /> Sign in to save
      </Button>
    );
  return (
    <div className="inline-action">
      <Button
        variant="outline"
        disabled={pending || saved.loading || Boolean(saved.error)}
        aria-pressed={Boolean(item)}
        aria-label={
          itemName
            ? `${pending ? "Saving" : item ? "Unsave" : "Save"} ${itemName}`
            : undefined
        }
        onClick={toggle}
      >
        <Icon aria-hidden="true" />
        {pending ? "Saving…" : item ? "Unsave" : "Save"}
      </Button>
      {saved.error && (
        <Button variant="outline" onClick={saved.reload}>
          Retry saved items
        </Button>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
export function AlertForm({
  kind,
  itemId,
}: {
  kind: "event" | "movie";
  itemId: number;
}) {
  const auth = useAuth();
  const [price, setPrice] = useState(""),
    [message, setMessage] = useState(""),
    [pending, setPending] = useState(false);
  const busy = useRef(false);
  if (!auth.user)
    return <p className="fine-print">Sign in to set a provider-price alert.</p>;
  return (
    <form
      className="alert-form"
      onSubmit={async (event) => {
        event.preventDefault();
        if (busy.current) return;
        busy.current = true;
        setPending(true);
        setMessage("");
        try {
          const alert = await auth.request<PriceAlert>("/alerts", {
            method: "POST",
            body: {
              [`${kind}_id`]: id(itemId),
              target_price: Number(price),
              currency: "USD",
            },
          });
          setMessage(
            alert.triggered_at
              ? "Alert saved. A stored price matched your target."
              : "Price alert saved.",
          );
        } catch (error) {
          setMessage((error as Error).message);
        } finally {
          busy.current = false;
          setPending(false);
        }
      }}
    >
      <p className="fine-print">
        Provider-price alerts watch stored prices, including illustrative seed
        estimates. They do not reserve tickets, report local stock, or give you
        ownership.
      </p>
      <label htmlFor={`alert-${kind}-${itemId}`}>
        Alert me at or below (USD)
      </label>
      <div className="inline-action">
        <input
          id={`alert-${kind}-${itemId}`}
          type="number"
          min="0.01"
          max="99999999.99"
          step="0.01"
          required
          value={price}
          onChange={(e) => setPrice(e.target.value)}
        />
        <Button type="submit" variant="outline" disabled={pending}>
          {pending ? "Saving…" : "Set alert"}
        </Button>
      </div>
      {message && (
        <p role="status">
          {message} <Link to="/alerts">View alerts</Link>
        </p>
      )}
    </form>
  );
}
export function Offer({
  price,
  selectable = true,
}: {
  price: Price;
  selectable?: boolean;
}) {
  return (
    <div className="offer-row">
      <div>
        <strong>{price.source}</strong>
        <p className="fine-print">
          {price.source === "seed"
            ? "Illustrative seed estimate"
            : "Stored starting price · fees unverified"}
        </p>
        <p className="fine-print">
          Price recorded {new Date(price.fetched_at).toLocaleString()}
        </p>
      </div>
      <div className="offer-action">
        <span className="price">{money(price.min_price, price.currency)}</span>
        <p className="fine-print">
          {selectable
            ? "Provider price only · local inventory is separate"
            : "Provider offer unavailable"}
        </p>
      </div>
    </div>
  );
}
export function errorMessage(error: unknown): string {
  return error instanceof ApiError || error instanceof Error
    ? error.message
    : "Please try again.";
}
