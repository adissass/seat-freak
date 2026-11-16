export type Category = "Music" | "Sports" | "Theatre";
export type Listing = {
  id: string;
  seller: string;
  priceCents: number;
  description: string;
};
export type Event = {
  id: string;
  name: string;
  posterTitle: string[];
  category: Category;
  startsAt: string;
  venue: string;
  city: string;
  description: string;
  color: "blue" | "orange" | "ink";
  listings: Listing[];
};

// Fictional fixtures for the UI slice; no prices or availability are live.
export const events: Event[] = [
  {
    id: "hollow-pines",
    name: "Hollow Pines Live",
    posterTitle: ["HOLLOW", "PINES"],
    category: "Music",
    startsAt: "2026-11-20T19:30:00-05:00",
    venue: "Moss Arts Center",
    city: "Blacksburg, VA",
    description:
      "An intimate set, a room full of friends, and a reason to stay out a little later. Catch Hollow Pines live at Moss Arts Center.",
    color: "blue",
    listings: [
      {
        id: "hp-a",
        seller: "Seller A",
        priceCents: 3250,
        description: "General admission",
      },
      {
        id: "hp-b",
        seller: "Seller B",
        priceCents: 3500,
        description: "General admission",
      },
    ],
  },
  {
    id: "rails-sentinels",
    name: "Rails vs. Sentinels",
    posterTitle: ["RAILS VS.", "SENTINELS"],
    category: "Sports",
    startsAt: "2026-11-21T18:00:00-05:00",
    venue: "Berglund Center",
    city: "Roanoke, VA",
    description:
      "Pick a side and bring your people. An evening game at Berglund Center, with general admission tickets to get you in the mix.",
    color: "orange",
    listings: [
      {
        id: "rs-a",
        seller: "Seller A",
        priceCents: 1500,
        description: "General admission",
      },
      {
        id: "rs-b",
        seller: "Seller B",
        priceCents: 1900,
        description: "General admission",
      },
    ],
  },
  {
    id: "after-hours",
    name: "After Hours: A New Play",
    posterTitle: ["AFTER", "HOURS"],
    category: "Theatre",
    startsAt: "2026-11-22T20:00:00-05:00",
    venue: "Lyric Theatre",
    city: "Blacksburg, VA",
    description:
      "One late shift. Three strangers. A new play about the conversations that only happen after the rest of the city goes home.",
    color: "ink",
    listings: [
      {
        id: "ah-a",
        seller: "Seller A",
        priceCents: 2200,
        description: "General admission",
      },
      {
        id: "ah-b",
        seller: "Seller B",
        priceCents: 2600,
        description: "General admission",
      },
    ],
  },
  {
    id: "river-sessions",
    name: "The River Sessions",
    posterTitle: ["RIVER", "SESSIONS"],
    category: "Music",
    startsAt: "2026-11-27T19:00:00-05:00",
    venue: "The Spot",
    city: "Richmond, VA",
    description:
      "An acoustic double bill from two fictional local favorites. A small stage, a close crowd, and a full evening of music.",
    color: "orange",
    listings: [
      {
        id: "rv-a",
        seller: "Seller A",
        priceCents: 1800,
        description: "Standing room",
      },
      {
        id: "rv-b",
        seller: "Seller B",
        priceCents: 2100,
        description: "Standing room",
      },
    ],
  },
  {
    id: "winter-classic",
    name: "The Winter Classic",
    posterTitle: ["WINTER", "CLASSIC"],
    category: "Sports",
    startsAt: "2026-11-28T14:00:00-05:00",
    venue: "Memorial Arena",
    city: "Charlottesville, VA",
    description:
      "A weekend matchup made for a day out. Compare general admission options for this fictional seasonal tournament.",
    color: "ink",
    listings: [
      {
        id: "wc-a",
        seller: "Seller A",
        priceCents: 2800,
        description: "General admission",
      },
      {
        id: "wc-b",
        seller: "Seller B",
        priceCents: 3100,
        description: "General admission",
      },
    ],
  },
  {
    id: "blue-room",
    name: "Blue Room Ensemble",
    posterTitle: ["BLUE ROOM", "ENSEMBLE"],
    category: "Music",
    startsAt: "2026-12-04T20:30:00-05:00",
    venue: "Jefferson Hall",
    city: "Roanoke, VA",
    description:
      "Jazz, improvisation, and a little room to get lost in it. Spend an evening with the fictional Blue Room Ensemble.",
    color: "blue",
    listings: [
      {
        id: "br-a",
        seller: "Seller A",
        priceCents: 2400,
        description: "General admission",
      },
      {
        id: "br-b",
        seller: "Seller B",
        priceCents: 2750,
        description: "General admission",
      },
    ],
  },
];

export function getEvent(id: string | undefined) {
  return events.find((event) => event.id === id);
}
export function lowestPrice(event: Event) {
  return Math.min(...event.listings.map((listing) => listing.priceCents));
}
export function formatMoney(cents: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(cents / 100);
}
export function formatDate(value: string) {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    weekday: "short",
    month: "short",
    day: "numeric",
  }).format(new Date(value));
}
export function formatTime(value: string) {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}
