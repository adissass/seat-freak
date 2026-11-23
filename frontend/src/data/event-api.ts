// API-mode event catalog: wire types from backend/schemas/catalog.py mapped onto the UI view.
import { apiRequest, checkedId, parseApiId, ApiError } from "@/lib/api";
import { posterColor, posterLines, toMoney, type EventView, type Money, type PriceKind } from "@/data/catalog";

type PriceOut = {
  listing_id: number;
  source: string;
  min_price: number;
  max_price: number | null;
  currency: string;
  url: string | null;
  fetched_at: string;
};

type EventSummaryOut = {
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

type EventDetailOut = Omit<EventSummaryOut, "venue_name" | "city" | "state" | "cheapest_price" | "currency" | "cheapest_source"> & {
  description: string | null;
  venue: { name: string; address: string | null; city: string; state: string | null; postal_code: string | null };
  performers: { id: number; name: string; is_headliner: boolean }[];
  sources: {
    source: string;
    url: string | null;
    sale_status: string;
    available: boolean;
    fetched_at: string;
    current_price: PriceOut | null;
  }[];
  price_history: { source: string; min_price: number; max_price: number | null; currency: string; fetched_at: string }[];
};

type PageOut<T> = { total: number; limit: number; offset: number; items: T[] };

export const PAGE_SIZE = 12;
export const API_CATEGORIES = ["Music", "Sports", "Arts & Theatre"];

export type EventQuery = {
  q: string;
  category: string;
  city: string;
  start: string | null;
  end: string | null;
  sort: "date" | "price";
  page: number;
};

export type EventResults = { total: number; offset: number; items: EventView[] };

export type SourceOffer = {
  source: string;
  label: string;
  saleStatus: string;
  available: boolean;
  price: Money | null;
  priceKind: PriceKind;
  fetchedAt: string;
  url: string | null;
};

export type EventDetailView = EventView & {
  status: string;
  description: string | null;
  address: string | null;
  performers: { name: string; headliner: boolean }[];
  offers: SourceOffer[];
  history: { source: string; price: Money | null; fetchedAt: string }[];
};

const SOURCE_LABELS: Record<string, string> = {
  ticketmaster: "Ticketmaster",
  seatgeek: "SeatGeek",
  seed: "Seed estimate",
  "demo-seller-a": "Demo seller A",
  "demo-seller-b": "Demo seller B",
};

export function sourceLabel(source: string) {
  return SOURCE_LABELS[source] ?? source.replace(/[-_]+/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

const priceKind = (source: string | null): PriceKind => (source === "seed" ? "estimate" : "stored");

function place(city: string, state: string | null) {
  return state ? `${city}, ${state}` : city;
}

function toView(e: EventSummaryOut): EventView {
  const id = checkedId(e.id);
  return {
    key: String(id),
    name: e.name,
    category: e.category,
    startsAt: e.starts_at,
    timeTba: e.time_tba,
    timezone: e.timezone,
    venue: e.venue_name,
    city: place(e.city, e.state),
    imageUrl: e.image_url,
    fromPrice: toMoney(e.cheapest_price, e.currency),
    priceKind: priceKind(e.cheapest_source),
    posterTitle: posterLines(e.name),
    color: posterColor(id),
  };
}

export async function listApiEvents(query: EventQuery, signal: AbortSignal): Promise<EventResults> {
  const page = await apiRequest<PageOut<EventSummaryOut>>("/events", {
    signal,
    query: {
      q: query.q.trim(),
      category: query.category === "all" ? null : query.category,
      city: query.city.trim(),
      start: query.start,
      end: query.end,
      sort: query.sort,
      order: "asc",
      limit: PAGE_SIZE,
      offset: query.page * PAGE_SIZE,
    },
  });
  return { total: page.total, offset: page.offset, items: page.items.map(toView) };
}

/** Resolves null for ids that can't exist or that the API reports missing. */
export async function getApiEvent(routeId: string | undefined, signal: AbortSignal): Promise<EventDetailView | null> {
  const id = parseApiId(routeId);
  if (id === null) return null;
  let e: EventDetailOut;
  try {
    e = await apiRequest<EventDetailOut>(`/events/${id}`, { signal });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
  const offers = e.sources.map((s) => ({
    source: s.source,
    label: sourceLabel(s.source),
    saleStatus: s.sale_status,
    available: s.available,
    price: s.current_price ? toMoney(s.current_price.min_price, s.current_price.currency) : null,
    priceKind: priceKind(s.source),
    fetchedAt: s.current_price?.fetched_at ?? s.fetched_at,
    url: s.url,
  }));
  const priced = offers.filter((o) => o.available && o.price);
  const oneCurrency = new Set(priced.map((o) => o.price!.currency)).size === 1;
  const cheapest = oneCurrency ? priced.sort((a, b) => a.price!.minor - b.price!.minor)[0] : undefined;
  return {
    ...toView({
      ...e,
      venue_name: e.venue.name,
      city: e.venue.city,
      state: e.venue.state,
      cheapest_price: null,
      currency: null,
      cheapest_source: cheapest?.source ?? null,
    }),
    fromPrice: cheapest?.price ?? null,
    status: e.status,
    description: e.description,
    address: e.venue.address,
    performers: e.performers.map((p) => ({ name: p.name, headliner: p.is_headliner })),
    offers,
    history: e.price_history
      .map((h) => ({ source: sourceLabel(h.source), price: toMoney(h.min_price, h.currency), fetchedAt: h.fetched_at }))
      .reverse(),
  };
}
