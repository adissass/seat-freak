// Fixture-backed movie data access. Screens only use these async functions, so #29 can replace this module
// with an API adapter (GET /api/movies, /api/movies/{id}, /api/movies/{id}/showtimes) without changing screens.

import {
  distanceMiles,
  localDay,
  movies,
  showtimes,
  theaters,
  zipOrigins,
  type Movie,
  type Showtime,
  type Theater,
  type ZipOrigin,
} from "@/data/movies";

const LATENCY_MS = 120;

function later<T>(value: T): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), LATENCY_MS));
}

export type MovieQuery = { q: string; genre: string };

export function listMovies({ q, genre }: MovieQuery): Promise<Movie[]> {
  const term = q.trim().toLowerCase();
  return later(
    movies.filter(
      (movie) =>
        movie.title.toLowerCase().includes(term) && (genre === "all" || movie.genres.includes(genre)),
    ),
  );
}

export function getMovie(id: string | undefined): Promise<Movie | undefined> {
  return later(movies.find((movie) => movie.id === id));
}

export type ShowtimeQuery = { movieId: string; zip: string; radiusMiles: number; day: string };
export type NearbyShowtime = Showtime & { theater: Theater; miles: number; date: string };
export type TheaterShowtimes = { theater: Theater; miles: number; showtimes: NearbyShowtime[] };
export type ShowtimeResult =
  | { kind: "ok"; origin: ZipOrigin; theaters: TheaterShowtimes[] }
  | { kind: "unknown-zip"; zip: string; supported: ZipOrigin[] };

export function findShowtimes({ movieId, zip, radiusMiles, day }: ShowtimeQuery): Promise<ShowtimeResult> {
  const origin = zipOrigins.find((o) => o.zip === zip);
  if (!origin) return later({ kind: "unknown-zip", zip, supported: zipOrigins });
  const nearby = showtimes
    .filter((s) => s.movieId === movieId && localDay(s.day) === day)
    .map((s) => {
      const theater = theaters.find((t) => t.id === s.theaterId)!;
      return { ...s, theater, miles: distanceMiles(origin, theater), date: localDay(s.day) };
    })
    .filter((s) => s.miles <= radiusMiles)
    .sort((a, b) => a.miles - b.miles || a.time.localeCompare(b.time));
  const grouped = new Map<string, TheaterShowtimes>();
  for (const s of nearby) {
    const group = grouped.get(s.theaterId) ?? { theater: s.theater, miles: s.miles, showtimes: [] };
    group.showtimes.push(s);
    grouped.set(s.theaterId, group);
  }
  return later({ kind: "ok", origin, theaters: [...grouped.values()] });
}
