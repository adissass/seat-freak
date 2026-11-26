// Fictional movies, theaters and showtimes for the movie flow (#10). Nothing here is live data:
// titles, schedules and prices are illustrative. Theater names and places are real local cinemas.
// Shapes mirror GET /api/movies, /api/movies/{id} and /api/movies/{id}/showtimes so #29 can map API responses onto them.

import nightShift from "@/assets/posters/night-shift.svg";
import signal from "@/assets/posters/signal.svg";
import longHaul from "@/assets/posters/long-haul.svg";
import lanterns from "@/assets/posters/lanterns.svg";

export const SHOWTIME_TIMEZONE = "America/New_York";
export const SHOWTIME_TIMEZONE_LABEL = "ET";

export type Movie = {
  id: string;
  title: string;
  posterUrl: string | null;
  genres: string[];
  releaseDate: string | null; // calendar date, YYYY-MM-DD
  runtimeMinutes: number | null;
  overview: string | null;
};

export type Theater = {
  id: string;
  name: string;
  city: string;
  latitude: number;
  longitude: number;
};

export type Showtime = {
  id: string;
  movieId: string;
  theaterId: string;
  day: number; // days after today (local), so the demo schedule never goes stale
  time: string; // local HH:MM
  format: "standard" | "3d" | "imax";
  priceCents: number | null; // null = price unavailable, never shown as zero
};

export type ZipOrigin = { zip: string; label: string; latitude: number; longitude: number };

export const movies: Movie[] = [
  {
    id: "night-shift",
    title: "Night Shift at the Lyric",
    posterUrl: nightShift,
    genres: ["Comedy", "Drama"],
    releaseDate: "2026-10-30",
    runtimeMinutes: 104,
    overview:
      "A projectionist, a closing manager and one very late customer keep a small-town cinema running through the longest night of the year.",
  },
  {
    id: "signal",
    title: "Signal Over Blue Ridge",
    posterUrl: signal,
    genres: ["Science Fiction", "Thriller"],
    releaseDate: "2026-11-13",
    runtimeMinutes: 118,
    overview:
      "When every radio in the valley starts playing the same song, a fire lookout has one weekend to find out who is broadcasting.",
  },
  {
    id: "long-haul",
    title: "The Long Haul Home",
    posterUrl: longHaul,
    genres: ["Adventure", "Family"],
    releaseDate: "2026-11-20",
    runtimeMinutes: 96,
    overview: "Two siblings, one borrowed truck and eleven hundred miles to make it home for the holidays.",
  },
  {
    id: "lanterns",
    title: "Paper Lanterns",
    posterUrl: lanterns,
    genres: ["Animation", "Family"],
    releaseDate: "2026-11-06",
    runtimeMinutes: 88,
    overview: "A paper lantern drifts loose from a festival and sets out to find the street where it was made.",
  },
  {
    id: "stage-fright",
    title: "Stage Fright Club",
    posterUrl: null,
    genres: ["Comedy", "Horror"],
    releaseDate: "2026-10-23",
    runtimeMinutes: 99,
    overview: "An improv troupe rents a haunted theater for rehearsals. The theater has notes.",
  },
  {
    id: "kestrel",
    title: "Untitled Kestrel Project",
    posterUrl: null,
    genres: [],
    releaseDate: null,
    runtimeMinutes: null,
    overview: null,
  },
];

export const theaters: Theater[] = [
  { id: "lyric", name: "The Lyric Theatre", city: "Blacksburg, VA", latitude: 37.2296, longitude: -80.4139 },
  { id: "regal-nrv", name: "Regal New River Valley", city: "Christiansburg, VA", latitude: 37.1497, longitude: -80.412 },
  { id: "grandin", name: "Grandin Theatre", city: "Roanoke, VA", latitude: 37.2716, longitude: -79.9858 },
];

export const zipOrigins: ZipOrigin[] = [
  { zip: "24060", label: "Blacksburg", latitude: 37.2296, longitude: -80.4139 },
  { zip: "24061", label: "Virginia Tech", latitude: 37.2249, longitude: -80.422 },
  { zip: "24073", label: "Christiansburg", latitude: 37.1298, longitude: -80.4089 },
  { zip: "24015", label: "Roanoke", latitude: 37.2716, longitude: -79.9858 },
];

export const RADIUS_OPTIONS = [5, 10, 25, 50];
export const SHOWTIME_DAYS = 7;

export const showtimes: Showtime[] = [
  { id: "ns-1", movieId: "night-shift", theaterId: "lyric", day: 0, time: "16:30", format: "standard", priceCents: 700 },
  { id: "ns-2", movieId: "night-shift", theaterId: "lyric", day: 0, time: "19:00", format: "standard", priceCents: 900 },
  { id: "ns-3", movieId: "night-shift", theaterId: "grandin", day: 0, time: "21:45", format: "standard", priceCents: 1000 },
  { id: "ns-4", movieId: "night-shift", theaterId: "lyric", day: 1, time: "19:00", format: "standard", priceCents: 900 },
  { id: "ns-5", movieId: "night-shift", theaterId: "grandin", day: 2, time: "13:15", format: "standard", priceCents: 800 },
  { id: "sg-1", movieId: "signal", theaterId: "regal-nrv", day: 0, time: "19:00", format: "imax", priceCents: 1950 },
  { id: "sg-2", movieId: "signal", theaterId: "regal-nrv", day: 0, time: "21:45", format: "standard", priceCents: 1350 },
  { id: "sg-3", movieId: "signal", theaterId: "grandin", day: 0, time: "19:00", format: "standard", priceCents: 1000 },
  { id: "sg-4", movieId: "signal", theaterId: "regal-nrv", day: 1, time: "16:30", format: "3d", priceCents: 1350 },
  { id: "sg-5", movieId: "signal", theaterId: "lyric", day: 3, time: "21:45", format: "standard", priceCents: 900 },
  { id: "lh-1", movieId: "long-haul", theaterId: "lyric", day: 0, time: "13:15", format: "standard", priceCents: 700 },
  { id: "lh-2", movieId: "long-haul", theaterId: "regal-nrv", day: 0, time: "16:30", format: "standard", priceCents: 1050 },
  { id: "lh-3", movieId: "long-haul", theaterId: "regal-nrv", day: 1, time: "13:15", format: "3d", priceCents: 1350 },
  { id: "pl-1", movieId: "lanterns", theaterId: "regal-nrv", day: 0, time: "13:15", format: "standard", priceCents: 1050 },
  { id: "pl-2", movieId: "lanterns", theaterId: "grandin", day: 1, time: "16:30", format: "standard", priceCents: 800 },
  { id: "sf-1", movieId: "stage-fright", theaterId: "grandin", day: 0, time: "21:45", format: "standard", priceCents: null },
  { id: "sf-2", movieId: "stage-fright", theaterId: "lyric", day: 0, time: "21:45", format: "standard", priceCents: 900 },
  { id: "sf-3", movieId: "stage-fright", theaterId: "lyric", day: 4, time: "19:00", format: "standard", priceCents: null },
];

export const allGenres = [...new Set(movies.flatMap((m) => m.genres))].sort();

export function distanceMiles(a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }) {
  const rad = (d: number) => (d * Math.PI) / 180;
  const h =
    Math.sin(rad(b.latitude - a.latitude) / 2) ** 2 +
    Math.cos(rad(a.latitude)) * Math.cos(rad(b.latitude)) * Math.sin(rad(b.longitude - a.longitude) / 2) ** 2;
  return 2 * 3958.8 * Math.asin(Math.sqrt(h));
}

function localParts(date: Date) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: SHOWTIME_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  const get = (type: string) => Number(parts.find((p) => p.type === type)!.value);
  return { year: get("year"), month: get("month"), day: get("day") };
}

/** Local calendar date (YYYY-MM-DD) `offset` days after today in the showtime timezone. */
export function localDay(offset: number, now = new Date()) {
  const { year, month, day } = localParts(now);
  const date = new Date(Date.UTC(year, month - 1, day + offset));
  return date.toISOString().slice(0, 10);
}

export function formatCalendarDate(value: string, options: Intl.DateTimeFormatOptions = { month: "short", day: "numeric", year: "numeric" }) {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("en-US", { ...options, timeZone: "UTC" }).format(new Date(Date.UTC(year, month - 1, day)));
}

export function formatClock(time: string) {
  const [hours, minutes] = time.split(":").map(Number);
  return new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone: "UTC" }).format(
    new Date(Date.UTC(2000, 0, 1, hours, minutes)),
  );
}

export function formatRuntime(minutes: number) {
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} hr ${minutes % 60} min` : `${minutes} min`;
}

export const FORMAT_LABELS: Record<Showtime["format"], string> = { standard: "Standard", "3d": "3D", imax: "IMAX" };
