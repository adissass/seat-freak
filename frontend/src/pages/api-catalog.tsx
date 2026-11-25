import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { PageState } from "@/components/page-state";
import {
  AlertForm,
  Offer,
  RequestState,
  SaveItemButton,
} from "@/components/api-common";
import { api, id, money, query, when } from "@/lib/api";
import type {
  EventDetail,
  EventSummary,
  Movie,
  MovieDetail,
  Page,
  Price,
  Showtime,
} from "@/lib/api";
import { useResource } from "@/lib/use-resource";

export function Artwork({
  title,
  image,
  movie = false,
}: {
  title: string;
  image: string | null;
  movie?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [image]);
  return image && !failed ? (
    <img
      className={`catalog-artwork ${movie ? "movie-artwork" : ""}`}
      src={image}
      alt=""
      loading="lazy"
      onError={() => setFailed(true)}
    />
  ) : (
    <div
      className={`event-poster poster-blue catalog-artwork ${movie ? "movie-artwork" : ""}`}
      aria-hidden="true"
    >
      <div className="poster-title">
        <span>{title}</span>
      </div>
    </div>
  );
}
export function EventTile({ event }: { event: EventSummary }) {
  return (
    <article className="event-card">
      <Link to={`/events/${id(event.id)}`} aria-label={`View ${event.name}`}>
        <Artwork title={event.name} image={event.image_url} />
      </Link>
      <div className="event-card-heading">
        <h3>
          <Link to={`/events/${event.id}`}>{event.name}</Link>
        </h3>
      </div>
      <p className="event-time">
        {when(event.starts_at, event.timezone, event.time_tba)}
      </p>
      <p className="event-location">
        {event.venue_name} · {event.city}
      </p>
      <p className="event-time">
        {event.parent_category ?? event.category} · {event.status}
      </p>
      <div className="event-card-actions">
        <div>
          <span className="price">
            {money(event.cheapest_price, event.currency)}
          </span>
          {event.cheapest_source === "seed" && (
            <p className="fine-print">Seed estimate</p>
          )}
        </div>
        <Button
          role="link"
          nativeButton={false}
          render={<Link to={`/events/${event.id}`} />}
        >
          Compare
        </Button>
      </div>
    </article>
  );
}
export function MovieTile({ movie }: { movie: Movie }) {
  return (
    <article className="event-card">
      <Link to={`/movies/${id(movie.id)}`} aria-label={`View ${movie.title}`}>
        <Artwork title={movie.title} image={movie.poster_url} movie />
      </Link>
      <div className="event-card-heading">
        <h3>
          <Link to={`/movies/${movie.id}`}>{movie.title}</Link>
        </h3>
      </div>
      <p className="event-time">
        {movie.release_date ?? "Release date unavailable"}
      </p>
      <p className="event-location">
        {movie.genres.map((g) => g.name).join(" · ") || "Genre unavailable"}
      </p>
      <Button
        role="link"
        className="movie-details-link"
        nativeButton={false}
        render={<Link to={`/movies/${movie.id}`} />}
      >
        Find showtimes
      </Button>
    </article>
  );
}
export function CatalogPage({ movies = false }: { movies?: boolean }) {
  const [params, setParams] = useSearchParams();
  const [draft, setDraft] = useState(params.get("q") ?? "");
  useEffect(() => setDraft(params.get("q") ?? ""), [params]);
  const rawOffset = Number(params.get("offset") ?? 0);
  const offset =
    Number.isSafeInteger(rawOffset) && rawOffset >= 0 && rawOffset <= 1000000
      ? rawOffset
      : 0;
  const filters = movies
    ? {
        q: params.get("q") ?? "",
        genre: params.get("genre") ?? "",
        offset,
        limit: 20,
      }
    : {
        q: params.get("q") ?? "",
        city: params.get("city") ?? "",
        category: params.get("category") ?? "",
        sort: params.get("sort") === "price" ? "price" : "date",
        offset,
        limit: 20,
      };
  const path = `/${movies ? "movies" : "events"}${query(filters)}`;
  const result = useResource<Page<Movie> | Page<EventSummary>>(path, (signal) =>
    api(path, { signal }),
  );
  function update(key: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(key, value);
      else next.delete(key);
      next.delete("offset");
      return next;
    });
  }
  return (
    <div className="container page-section">
      <div className="section-heading">
        <div>
          <h1>{movies ? "Make it a movie night." : "Find your next night."}</h1>
          <p>
            {movies
              ? "Browse movies, then compare local theaters and showtimes."
              : "Browse upcoming events and compare stored seller prices."}
          </p>
        </div>
      </div>
      <form
        className="api-search"
        onSubmit={(e) => {
          e.preventDefault();
          update("q", draft);
        }}
      >
        <label>
          Search {movies ? "movies" : "events"}
          <input
            name="q"
            value={draft}
            maxLength={200}
            onChange={(e) => setDraft(e.target.value)}
          />
        </label>
        {movies ? (
          <label>
            Genre
            <input
              value={params.get("genre") ?? ""}
              maxLength={100}
              onChange={(e) => update("genre", e.target.value)}
              placeholder="e.g. Drama"
            />
          </label>
        ) : (
          <>
            <label>
              City
              <input
                value={params.get("city") ?? ""}
                maxLength={100}
                onChange={(e) => update("city", e.target.value)}
              />
            </label>
            <label>
              Category
              <select
                value={params.get("category") ?? ""}
                onChange={(e) => update("category", e.target.value)}
              >
                <option value="">All categories</option>
                <option>Music</option>
                <option>Sports</option>
                <option>Arts &amp; Theatre</option>
              </select>
            </label>
            <label>
              Sort by
              <select
                value={params.get("sort") ?? "date"}
                onChange={(e) => update("sort", e.target.value)}
              >
                <option value="date">Date</option>
                <option value="price">Price</option>
              </select>
            </label>
          </>
        )}
        <Button type="submit">Search</Button>
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setDraft("");
            setParams({});
          }}
        >
          Clear filters
        </Button>
      </form>
      <RequestState {...result} />
      {result.data && (
        <>
          <p className="results-toolbar" role="status">
            {result.data.total} {movies ? "movies" : "events"}
          </p>
          <div className={`events-grid ${movies ? "movies-grid" : ""}`}>
            {movies
              ? (result.data.items as Movie[]).map((movie) => (
                  <MovieTile key={movie.id} movie={movie} />
                ))
              : (result.data.items as EventSummary[]).map((event) => (
                  <EventTile key={event.id} event={event} />
                ))}
          </div>
          {result.data.items.length === 0 && (
            <PageState
              title="Nothing on this list yet."
              description="Try a different search or clear your filters."
            />
          )}
          <div className="pagination">
            <Button
              variant="outline"
              disabled={offset === 0}
              onClick={() =>
                setParams((p) => {
                  const n = new URLSearchParams(p);
                  n.set("offset", String(Math.max(0, offset - 20)));
                  return n;
                })
              }
            >
              Previous
            </Button>
            <span>Page {Math.floor(offset / 20) + 1}</span>
            <Button
              variant="outline"
              disabled={offset + 20 >= result.data.total}
              onClick={() =>
                setParams((p) => {
                  const n = new URLSearchParams(p);
                  n.set("offset", String(offset + 20));
                  return n;
                })
              }
            >
              Next
            </Button>
          </div>
        </>
      )}
      <p className="catalog-note">
        Prices labeled seed are illustrative estimates. Stored prices do not
        guarantee current seller availability.
      </p>
    </div>
  );
}
export function upcoming(
  starts: string,
  timezone: string | null,
  tba: boolean,
): boolean {
  if (!tba) return Date.parse(starts) > Date.now();
  const formatter = new Intl.DateTimeFormat("sv-SE", {
    timeZone: timezone ?? "America/New_York",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  return formatter.format(new Date(starts)) >= formatter.format(new Date());
}
export async function eventOffers(eventId: number, signal?: AbortSignal) {
  const event = await api<EventDetail>(`/events/${id(eventId)}`, { signal });
  const comparison = await api<{ by_source: Price[] }>(
    `/cheapest/events/${eventId}`,
    { signal },
  );
  const available =
    event.status !== "cancelled" &&
    upcoming(event.starts_at, event.timezone, event.time_tba);
  const offers = comparison.by_source.filter((price) => {
    const sources = event.sources.filter(
      (source) => source.source === price.source,
    );
    return (
      available &&
      (!sources.length ||
        sources.some((source) => source.available))
    );
  });
  return { event, offers };
}
export function ApiEventPage() {
  const { eventId } = useParams();
  const result = useResource(`event:${eventId}`, (signal) =>
    eventOffers(id(eventId), signal),
  );
  const data = result.data;
  return (
    <div className="container page-section">
      <Link className="back-link" to="/">
        All events
      </Link>
      <RequestState {...result} />
      {data && (
        <>
          <div className="event-page-heading">
            <div>
              <h1>{data.event.name}</h1>
              <p>
                {data.event.category} · {data.event.status}
              </p>
            </div>
            <SaveItemButton kind="event" itemId={data.event.id} />
          </div>
          <div className="event-detail-grid">
            <div>
              <Artwork title={data.event.name} image={data.event.image_url} />
              <dl className="event-facts">
                <div>
                  <dt>When</dt>
                  <dd>
                    {when(
                      data.event.starts_at,
                      data.event.timezone,
                      data.event.time_tba,
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Where</dt>
                  <dd>
                    {data.event.venue.name}
                    <br />
                    {data.event.venue.city}
                  </dd>
                </div>
              </dl>
              <p>{data.event.description ?? "No description available."}</p>
              <AlertForm kind="event" itemId={data.event.id} />
            </div>
            <section className="comparison-panel">
              <h2>Compare sellers.</h2>
              <p>
                Starting prices per ticket. Confirmed totals appear on your
                simulated order.
              </p>
              {data.offers.map((price) => (
                <Offer
                  key={price.listing_id}
                  price={price}
                  checkout={`/checkout/events/${eventId}?listing=${id(price.listing_id)}`}
                />
              ))}
              {!data.offers.length && (
                <p>
                  No available offers. Browse another event or set a price
                  alert.
                </p>
              )}
              {data.event.sources.some((source) => !source.available) && (
                <p className="fine-print">
                  Unavailable seller links remain in the event history.
                </p>
              )}
            </section>
          </div>
          {data.event.price_history.length > 0 && (
            <section className="price-history">
              <h2>Stored price history</h2>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Seller</th>
                      <th>Starting price</th>
                      <th>Recorded</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.event.price_history.map((point, index) => (
                      <tr key={index}>
                        <td>{point.source}</td>
                        <td>{money(point.min_price, point.currency)}</td>
                        <td>{new Date(point.fetched_at).toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
export function ApiMoviePage() {
  const { movieId } = useParams();
  const [params, setParams] = useSearchParams();
  const movie = useResource(`movie:${movieId}`, (signal) =>
    api<MovieDetail>(`/movies/${id(movieId)}`, { signal }),
  );
  const filters = query({
    zip: params.get("zip") ?? "",
    day: params.get("day") ?? "",
    radius_miles: params.get("radius_miles") ?? "25",
    limit: 200,
  });
  const shows = useResource(`showtimes:${movieId}:${filters}`, (signal) =>
    api<Showtime[]>(`/movies/${id(movieId)}/showtimes${filters}`, { signal }),
  );
  return (
    <div className="container page-section">
      <Link className="back-link" to="/movies">
        All movies
      </Link>
      <RequestState {...movie} />
      {movie.data && (
        <>
          <div className="event-page-heading">
            <div>
              <h1>{movie.data.title}</h1>
              <p>
                {movie.data.release_date ?? "Release date unavailable"} ·{" "}
                {movie.data.runtime_minutes === null
                  ? "Runtime unavailable"
                  : `${movie.data.runtime_minutes} minutes`}
              </p>
            </div>
            <SaveItemButton kind="movie" itemId={movie.data.id} />
          </div>
          <div className="movie-detail-layout">
            <Artwork
              title={movie.data.title}
              image={movie.data.poster_url}
              movie
            />
            <div>
              <p>{movie.data.overview ?? "No synopsis available."}</p>
              <p className="movie-genres">
                {movie.data.genres.map((g) => g.name).join(" · ")}
              </p>
              <AlertForm kind="movie" itemId={movie.data.id} />
            </div>
          </div>
          <section className="showtimes-section">
            <h2>Find a showing.</h2>
            <form
              className="api-search"
              onSubmit={(e) => {
                e.preventDefault();
                const form = new FormData(e.currentTarget);
                const next = new URLSearchParams();
                for (const key of ["zip", "day", "radius_miles"]) {
                  const value = String(form.get(key) ?? "");
                  if (value) next.set(key, value);
                }
                setParams(next);
              }}
              key={params.toString()}
            >
              <label>
                ZIP code
                <input
                  name="zip"
                  inputMode="numeric"
                  pattern="[0-9]{5}(-[0-9]{4})?"
                  defaultValue={params.get("zip") ?? ""}
                  placeholder="All stored theaters"
                />
              </label>
              <label>
                Day
                <input
                  name="day"
                  type="date"
                  defaultValue={params.get("day") ?? ""}
                />
              </label>
              <label>
                Radius (miles)
                <input
                  name="radius_miles"
                  type="number"
                  min="1"
                  max="200"
                  defaultValue={params.get("radius_miles") ?? "25"}
                />
              </label>
              <Button type="submit">Find showtimes</Button>
            </form>
            <p className="fine-print">
              Without a day, the next seven days are shown. ZIP codes must match
              a known theater or venue. Results are limited to 200 showtimes;
              use a day or ZIP to narrow them.
            </p>
            <RequestState {...shows} />
            {shows.data?.length === 0 && (
              <PageState
                title="No showtimes found."
                description="Try another day or location."
              />
            )}
            {shows.data?.map((show) => (
              <article key={show.showtime_id} className="showtime-row">
                <div>
                  <h3>{show.theater.name}</h3>
                  <p>
                    {show.theater.city} · {show.format.toUpperCase()}
                  </p>
                  <p>{when(show.starts_at, show.timezone)}</p>
                  {show.distance_miles !== null && (
                    <p>{show.distance_miles.toFixed(1)} miles away</p>
                  )}
                </div>
                {show.price ? (
                  <Offer
                    price={show.price}
                    selectable={upcoming(show.starts_at, show.timezone, false)}
                    checkout={`/checkout/movies/${id(movieId)}?listing=${id(show.price.listing_id)}&${new URLSearchParams({ day: new Intl.DateTimeFormat("sv-SE", { timeZone: show.timezone }).format(new Date(show.starts_at)) })}`}
                  />
                ) : (
                  <p>Price unavailable</p>
                )}
              </article>
            ))}
          </section>
        </>
      )}
    </div>
  );
}
