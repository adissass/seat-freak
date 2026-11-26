// Local booking uses decimal strings and ticket identities, never provider listings.
export type BookingSection = {
  section_id: number;
  name: string;
  section_type: "assigned" | "ga";
  capacity: number;
  price: string;
  available_quantity: number;
  seats: {
    ticket_id: number;
    seat_id: number;
    row_number: string;
    seat_number: string;
    price: string;
    availability: "available" | "held" | "sold" | "cancelled";
  }[];
};
export type Inventory = {
  event_id: number;
  booking_state: "bookable" | "unconfigured" | "unavailable";
  reason: string | null;
  max_tickets_per_user: number | null;
  resale_enabled: boolean | null;
  currency: "USD";
  server_time: string;
  sections: BookingSection[];
};
export type Holds = {
  holds: {
    id: number;
    ticket_id: number;
    event_id: number;
    section_id: number;
    resale_id: number | null;
    quoted_price: string;
    expires_at: string;
    status: "active" | "completed" | "expired" | "cancelled";
  }[];
  server_time: string;
  currency: "USD";
};
export type BookingOrder = {
  id: number;
  event_id: number;
  status: "pending" | "completed" | "failed" | "cancelled";
  total_amount: string;
  currency: "USD";
  created_at: string;
  items: {
    ticket_id: number;
    section_id: number;
    seat_id: number | null;
    resale_id: number | null;
    price: string;
  }[];
  payment: {
    id: number;
    amount: string;
    status: "pending" | "succeeded" | "failed";
    payment_method: string;
  } | null;
};
export type OwnedTicket = {
  id: number;
  event_id: number;
  event_name: string;
  starts_at: string;
  timezone: string;
  venue_name: string;
  section_id: number;
  section_name: string;
  seat_id: number | null;
  row_number: string | null;
  seat_number: string | null;
  status: "sold" | "cancelled";
  resale_enabled: boolean;
};
export type ResaleOffer = {
  id: number;
  ticket_id: number;
  event_id: number;
  section_id: number;
  seat_id: number | null;
  seller_id: number;
  price: string;
  currency: "USD";
  status: "active" | "sold" | "cancelled";
  created_at: string;
};
export type BookingIntent = {
  userId: number;
  holdIds: number[];
  key: string;
  attempted: boolean;
};
const fields = [
  "booking_user",
  "booking_hold",
  "booking_key",
  "booking_attempted",
];
const positiveId = (n: number) => Number.isSafeInteger(n) && n > 0;

export function readBookingIntent(
  params: URLSearchParams,
  userId: number,
): BookingIntent | null {
  if (!fields.some((field) => params.has(field))) return null;
  const user = params.get("booking_user") ?? "";
  const holds = params.getAll("booking_hold");
  const key = params.get("booking_key") ?? "";
  if (
    params.getAll("booking_user").length !== 1 ||
    params.getAll("booking_key").length !== 1 ||
    params.getAll("booking_attempted").length > 1 ||
    !/^\d+$/.test(user) ||
    !positiveId(Number(user)) ||
    holds.length < 1 ||
    holds.length > 100 ||
    holds.some((value) => !/^\d+$/.test(value) || !positiveId(Number(value))) ||
    new Set(holds.map(Number)).size !== holds.length ||
    !/^[\x21-\x7e]{1,128}$/.test(key) ||
    (params.has("booking_attempted") && params.get("booking_attempted") !== "1")
  ) {
    throw new Error(
      "These booking recovery details are invalid. Start a new selection.",
    );
  }
  if (Number(user) !== userId)
    throw new Error(
      "This checkout belongs to another account. Start a new selection for this account.",
    );
  return {
    userId,
    holdIds: holds.map(Number).sort((a, b) => a - b),
    key,
    attempted: params.has("booking_attempted"),
  };
}
export function bookingParams(intent: BookingIntent): URLSearchParams {
  const params = new URLSearchParams({
    booking_user: String(intent.userId),
    booking_key: intent.key,
  });
  [...intent.holdIds]
    .sort((a, b) => a - b)
    .forEach((value) => params.append("booking_hold", String(value)));
  if (intent.attempted) params.set("booking_attempted", "1");
  readBookingIntent(params, intent.userId);
  return params;
}
export function bookingCents(value: string): number {
  if (!/^\d{1,8}(?:\.\d{1,2})?$/.test(value))
    throw new Error("Unsupported booking amount.");
  const [whole, fraction = ""] = value.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}
export function bookingMoney(value: string): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(bookingCents(value) / 100);
}
export function holdSeconds(holds: Holds, elapsedMs: number): number {
  if (!holds.holds.length || holds.holds.some((h) => h.status !== "active"))
    return 0;
  const time = Date.parse(holds.server_time);
  const expiry = Math.min(...holds.holds.map((h) => Date.parse(h.expires_at)));
  if (!Number.isFinite(time) || !Number.isFinite(expiry)) return 0;
  return Math.max(0, Math.floor((expiry - time - elapsedMs) / 1000));
}
export function ticketLabel(
  inventory: Inventory | undefined,
  ticketId: number,
  sectionId: number,
): string {
  const section = inventory?.sections.find((s) => s.section_id === sectionId);
  const seat = section?.seats.find((s) => s.ticket_id === ticketId);
  return seat
    ? `${section?.name} · Row ${seat.row_number} · Seat ${seat.seat_number}`
    : section?.section_type === "ga"
      ? `${section.name} · General admission`
      : `Section ${sectionId} · Ticket ${ticketId}`;
}
