export const dataMode = import.meta.env.VITE_DATA_MODE ?? "demo";
const configuredBase = import.meta.env.VITE_API_BASE_URL?.trim();
export const configurationError = !["demo", "api"].includes(dataMode)
  ? "VITE_DATA_MODE must be demo or api."
  : dataMode === "api" && !configuredBase
    ? "Set VITE_API_BASE_URL in the project .env, then restart the frontend."
    : null;
const base =
  configuredBase?.replace(/\/+$/, "").replace(/(?:\/api)+$/, "") + "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    public status = 0,
  ) {
    super(message);
  }
}
export type RequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  token?: string | null;
};
export async function api<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  if (configurationError) throw new ApiError(configurationError);
  if (dataMode !== "api")
    throw new ApiError("Backend requests are disabled in demo mode.");
  const { body, token, ...init } = options;
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    const timeout = AbortSignal.timeout(20000);
    response = await fetch(`${base}/${path.replace(/^\/+/, "")}`, {
      ...init,
      signal: init.signal ? AbortSignal.any([init.signal, timeout]) : timeout,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw error;
    throw new ApiError(
      "Couldn’t reach Seat Freak. Check that the backend is running, then try again.",
    );
  }
  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload?.detail;
    const message =
      response.status >= 500
        ? "The server couldn’t complete this request. Try again shortly."
        : typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? detail
                .map((d: { msg?: string }) => d.msg ?? "Invalid value")
                .join(". ")
            : `Request failed (${response.status}). Please try again.`;
    throw new ApiError(message, response.status);
  }
  if (payload === null)
    throw new ApiError(
      "The server returned an unreadable response. Please try again.",
    );
  validateIds(payload);
  return payload as T;
}

function validateIds(value: unknown): void {
  if (!value || typeof value !== "object") return;
  for (const [key, child] of Object.entries(value)) {
    if ((key === "id" || key.endsWith("_id")) && typeof child === "number") {
      try {
        id(child);
      } catch {
        throw new ApiError("The server returned an invalid or unsupported ID.");
      }
    } else if (child && typeof child === "object") validateIds(child);
  }
}

export function id(value: string | number | undefined): number {
  const number =
    typeof value === "string" && /^\d+$/.test(value) ? Number(value) : value;
  if (
    typeof number !== "number" ||
    !Number.isSafeInteger(number) ||
    number <= 0
  )
    throw new ApiError("This item has an invalid or unsupported ID.", 404);
  return number;
}
export function query(
  values: Record<string, string | number | undefined>,
): string {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== undefined && value !== "") params.set(key, String(value));
  });
  return params.size ? `?${params}` : "";
}
export function safeReturn(
  value: string | null,
  origin = window.location.origin,
): string {
  if (
    !value ||
    !value.startsWith("/") ||
    value.startsWith("//") ||
    /[\\\x00-\x1f]/.test(value)
  )
    return "/";
  try {
    const target = new URL(value, origin);
    return target.origin === origin &&
      !["/login", "/register"].includes(target.pathname)
      ? target.pathname + target.search
      : "/";
  } catch {
    return "/";
  }
}
export function money(
  value: number | null,
  currency: string | null = "USD",
): string {
  if (value === null || !currency) return "Price unavailable";
  return (
    new Intl.NumberFormat("en-US", { style: "currency", currency }).format(
      value,
    ) + ` ${currency}`
  );
}
export function cents(value: number): number {
  const result = Math.round(value * 100);
  if (!Number.isFinite(value) || value < 0 || !Number.isSafeInteger(result))
    throw new ApiError("Unsupported price.");
  return result;
}
export function when(
  starts: string,
  timezone: string | null,
  tba = false,
): string {
  const zone = timezone ?? (tba ? "America/New_York" : "UTC");
  return (
    new Intl.DateTimeFormat("en-US", {
      timeZone: zone,
      dateStyle: "medium",
      ...(tba ? {} : { timeStyle: "short" }),
    }).format(new Date(starts)) + (tba ? " · Time TBA" : ` · ${zone}`)
  );
}
export type Page<T> = {
  items: T[];
  total: number;
  limit: number;
  offset: number;
};
export type Price = {
  listing_id: number;
  source: string;
  min_price: number;
  max_price: number | null;
  currency: string;
  url: string | null;
  fetched_at: string;
};
export type EventSummary = {
  id: number;
  name: string;
  starts_at: string;
  timezone: string | null;
  time_tba: boolean;
  status: string;
  category: string | null;
  parent_category: string | null;
  venue_name: string;
  city: string;
  state: string | null;
  image_url: string | null;
  cheapest_price: number | null;
  currency: string | null;
  cheapest_source: string | null;
};
export type EventDetail = Pick<
  EventSummary,
  | "id"
  | "name"
  | "starts_at"
  | "timezone"
  | "time_tba"
  | "status"
  | "category"
  | "parent_category"
  | "image_url"
> & {
  description: string | null;
  venue: { name: string; city: string; state: string | null };
  sources: {
    source: string;
    external_id: string;
    url: string | null;
    sale_status: string;
    available: boolean;
    fetched_at: string;
    current_price: Price | null;
  }[];
  price_history: {
    source: string;
    min_price: number;
    currency: string;
    fetched_at: string;
  }[];
};
export type Movie = {
  id: number;
  title: string;
  release_date: string | null;
  poster_url: string | null;
  genres: { id: number; name: string }[];
  vote_average: number | null;
};
export type MovieDetail = Movie & {
  overview: string | null;
  runtime_minutes: number | null;
};
export type Showtime = {
  showtime_id: number;
  booking_event_id: number | null;
  movie_id: number;
  movie_title: string;
  starts_at: string;
  timezone: string;
  format: string;
  theater: { name: string; city: string | null; state: string | null };
  distance_miles: number | null;
  price: Price | null;
  booking_url: string | null;
};
export type User = { id: number; display_name: string; email: string };
export type SavedItem = {
  id: number;
  item_type: "event" | "movie";
  event: EventSummary | null;
  movie: Movie | null;
};
export type Order = {
  id: number;
  listing_id: number;
  item_type: "event" | "showtime";
  item_name: string;
  starts_at: string;
  timezone: string | null;
  time_tba: boolean;
  source: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  currency: string;
  status: string;
  created_at: string;
};
export type PriceAlert = {
  id: number;
  event_id: number | null;
  movie_id: number | null;
  item_name: string;
  target_price: number;
  currency: string;
  is_active: boolean;
  triggered_at: string | null;
  triggered_price: Price | null;
};
