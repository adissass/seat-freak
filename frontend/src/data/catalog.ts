// UI view of an event, shared by demo fixtures and API responses.
import { events as fixtures, lowestPrice, type Event } from "@/data/events";

export const DEFAULT_TIMEZONE = "America/New_York";

export type PosterColor = "blue" | "orange" | "ink";
export type Money = { minor: number; digits: number; currency: string };
export type PriceKind = "demo" | "estimate" | "stored";

export type EventView = {
  key: string;
  name: string;
  category: string | null;
  startsAt: string;
  timeTba: boolean;
  timezone: string | null;
  venue: string;
  city: string;
  imageUrl: string | null;
  fromPrice: Money | null;
  priceKind: PriceKind;
  posterTitle: string[];
  color: PosterColor;
};

export function fromFixture(event: Event): EventView {
  return {
    key: event.id,
    name: event.name,
    category: event.category,
    startsAt: event.startsAt,
    timeTba: false,
    timezone: DEFAULT_TIMEZONE,
    venue: event.venue,
    city: event.city,
    imageUrl: null,
    fromPrice: { minor: lowestPrice(event), digits: 2, currency: "USD" },
    priceKind: "demo",
    posterTitle: event.posterTitle,
    color: event.color,
  };
}

export const fixtureViews = fixtures.map(fromFixture);

/** Converts a decimal amount once into integer minor units; unknown currency codes return null. */
export function toMoney(amount: number | null | undefined, currency: string | null | undefined): Money | null {
  if (amount === null || amount === undefined || !currency || !Number.isFinite(amount)) return null;
  try {
    const digits = new Intl.NumberFormat("en-US", { style: "currency", currency }).resolvedOptions().maximumFractionDigits ?? 2;
    return { minor: Math.round(amount * 10 ** digits), digits, currency };
  } catch {
    return null;
  }
}

export function formatPrice(money: Money) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: money.currency }).format(
    money.minor / 10 ** money.digits,
  );
}

const ZONE_LABELS: Record<string, string> = {
  "America/New_York": "ET",
  "America/Chicago": "CT",
  "America/Denver": "MT",
  "America/Los_Angeles": "PT",
};

function validZone(zone: string | null) {
  if (!zone) return null;
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: zone });
    return zone;
  } catch {
    return null;
  }
}

function zoneLabel(zone: string, at: Date) {
  if (ZONE_LABELS[zone]) return ZONE_LABELS[zone];
  const part = new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "short" })
    .formatToParts(at)
    .find((p) => p.type === "timeZoneName");
  return part?.value ?? zone;
}

/**
 * Display rules from the API contract: timed events use their own timezone, or UTC (labelled) when it is
 * missing; time-TBA events show the local calendar date in their timezone (default America/New_York) and no clock time.
 */
export function eventWhen(event: Pick<EventView, "startsAt" | "timeTba" | "timezone">, withYear = false) {
  const at = new Date(event.startsAt);
  const zone = validZone(event.timezone) ?? (event.timeTba ? DEFAULT_TIMEZONE : "UTC");
  const date = new Intl.DateTimeFormat("en-US", {
    timeZone: zone,
    weekday: "short",
    month: "short",
    day: "numeric",
    ...(withYear ? { year: "numeric" } : {}),
  }).format(at);
  if (event.timeTba) return { date, time: "Time TBA" };
  const clock = new Intl.DateTimeFormat("en-US", { timeZone: zone, hour: "numeric", minute: "2-digit" }).format(at);
  return { date, time: `${clock} ${zone === "UTC" ? "UTC" : zoneLabel(zone, at)}` };
}

export function posterLines(name: string, width = 12, maxLines = 3) {
  const lines: string[] = [];
  for (const word of name.toUpperCase().split(/\s+/).filter(Boolean)) {
    const last = lines[lines.length - 1];
    if (last !== undefined && `${last} ${word}`.length <= width) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  if (lines.length > maxLines) {
    lines.length = maxLines;
    lines[maxLines - 1] = `${lines[maxLines - 1]}…`;
  }
  return lines;
}

const COLORS: PosterColor[] = ["blue", "orange", "ink"];
export function posterColor(id: number) {
  return COLORS[id % COLORS.length];
}
