import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "./auth-context";
import { useResource } from "./use-resource";
import { bookingParams, holdSeconds, readBookingIntent } from "./booking";
import type { BookingIntent, Holds } from "./booking";

const storageKey = "seatfreak.checkouts";
type Checkout = { eventId: number; name: string; intent: BookingIntent };
type CheckedCheckout = Checkout & { seconds: number | null };
const Context = createContext<{
  checkouts: CheckedCheckout[];
  remember: (checkout: Checkout) => void;
  forget: (key: string) => void;
} | null>(null);
function restored(): Checkout[] {
  try {
    const saved: unknown = JSON.parse(
      sessionStorage.getItem(storageKey) ?? "[]",
    );
    if (!Array.isArray(saved)) return [];
    return saved.filter(
      (c) =>
        c &&
        Number.isSafeInteger(c.eventId) &&
        c.eventId > 0 &&
        typeof c.name === "string" &&
        c.intent &&
        readBookingIntent(bookingParams(c.intent), c.intent.userId),
    );
  } catch {
    return [];
  }
}
export function checkoutHref(c: Checkout) {
  return `/book/events/${c.eventId}?${bookingParams(c.intent)}`;
}
export function ActiveCheckoutsProvider({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const location = useLocation();
  const [records, setRecords] = useState<Checkout[]>(restored);
  const closed = useRef(new Set<string>());
  const [now, setNow] = useState(performance.now());
  const own = records.filter((c) => c.intent.userId === auth.user?.id);
  const identity = JSON.stringify(own);
  const verified = useResource(
    auth.user && own.length
      ? `${auth.token}:${identity}:${location.key}`
      : null,
    async (signal) =>
      Promise.all(
        own.map(async (c) => {
          const started = performance.now();
          const holds = await auth.request<Holds>(
            `/booking/holds?${c.intent.holdIds.map((n) => `hold_ids=${n}`).join("&")}`,
            { signal },
          );
          return { key: c.intent.key, holds, started };
        }),
      ),
  );
  useEffect(() => {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(records));
    } catch {
      /* Memory-only checkout navigation still works. */
    }
  }, [records]);
  useEffect(() => {
    if (!auth.checking && !auth.user) setRecords([]);
  }, [auth.checking, auth.user]);
  useEffect(() => {
    if (!records.length) return;
    const timer = setInterval(() => setNow(performance.now()), 1000);
    const refresh = () => verified.reload();
    window.addEventListener("focus", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [records.length]);
  const remember = useCallback(
    (checkout: Checkout) =>
      setRecords((previous) => {
        // A late route effect must not resurrect a confirmed or released checkout.
        if (closed.current.has(checkout.intent.key)) return previous;
        const next = [
          ...previous.filter((c) => c.intent.key !== checkout.intent.key),
          checkout,
        ];
        return JSON.stringify(previous) === JSON.stringify(next)
          ? previous
          : next;
      }),
    [],
  );
  const forget = useCallback(
    (key: string) => {
      closed.current.add(key);
      setRecords((previous) => previous.filter((c) => c.intent.key !== key));
    },
    [],
  );
  const checkouts = own.map((c) => {
    const checked = verified.data?.find((v) => v.key === c.intent.key);
    return {
      ...c,
      seconds: checked
        ? holdSeconds(checked.holds, Math.max(0, now - checked.started))
        : null,
    };
  });
  return (
    <Context.Provider value={{ checkouts, remember, forget }}>
      {children}
    </Context.Provider>
  );
}
export function useActiveCheckouts() {
  const context = useContext(Context);
  if (!context) throw new Error("ActiveCheckoutsProvider is required");
  return context;
}
export function ActiveCheckoutNotice() {
  const { checkouts } = useActiveCheckouts();
  const { search } = useLocation();
  const current = new URLSearchParams(search).get("booking_key");
  return (
    <>
      {checkouts
        .filter((c) => c.intent.key !== current)
        .map((c) => (
          <aside
            className="active-checkout container"
            key={c.intent.key}
            aria-label="Unfinished checkout"
          >
            <div>
              <strong>{c.name}</strong>
              <p>
                {c.seconds === null
                  ? "Check your ticket hold before continuing."
                  : c.seconds > 0
                    ? `${c.intent.holdIds.length} ticket${c.intent.holdIds.length === 1 ? "" : "s"} held · ${Math.floor(c.seconds / 60)}:${String(c.seconds % 60).padStart(2, "0")} remaining`
                    : c.intent.attempted
                      ? "Review the result of your booking attempt."
                      : "Your hold has ended. Review your checkout."}
              </p>
            </div>
            <Link to={checkoutHref(c)}>
              {c.intent.attempted ? "Review checkout" : "Resume checkout"}
            </Link>
          </aside>
        ))}
    </>
  );
}
