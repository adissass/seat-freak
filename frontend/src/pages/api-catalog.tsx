import { useEffect, useState } from "react";
import {
  Link,
  useLocation,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { Button } from "@/components/ui/button";
import { PageState } from "@/components/page-state";
import {
  AlertForm,
  Offer,
  RequestState,
  SaveItemButton,
} from "@/components/api-common";
import {
  api,
  eventDateRange,
  id,
  money,
  movieShowtimeFilters,
  query,
  safeTimezone,
  when,
} from "@/lib/api";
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
import { BookingEntry } from "@/components/booking-entry";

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
export function EventTile({
  event,
  returnSearch,
}: {
  event: EventSummary;
  returnSearch?: string;
}) {
  const returnState = returnSearch
    ? { eventCatalogSearch: returnSearch }
    : undefined;
  return (
    <article className="event-card">
      <Link
        to={`/events/${id(event.id)}`}
        state={returnState}
        aria-label={`View ${event.name}`}
      >
        <Artwork title={event.name} image={event.image_url} />
      </Link>
      <div className="event-card-heading">
        <h3>
          <Link to={`/events/${event.id}`} state={returnState}>
            {event.name}
          </Link>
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
          render={<Link to={`/events/${event.id}`} state={returnState} />}
        >
          Compare
        </Button>
      </div>
    </article>
  );
}
export function MovieTile({
  movie,
  showSave = false,
}: {
  movie: Movie;
  showSave?: boolean;
}) {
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
      <div className="inline-action movie-details-link">
        <Button
          role="link"
          nativeButton={false}
          render={<Link to={`/movies/${movie.id}`} />}
        >
          Find showtimes
        </Button>
        {showSave && (
          <SaveItemButton
            kind="movie"
            itemId={movie.id}
            itemName={movie.title}
          />
        )}
      </div>
    </article>
  );
}
const eventCategories = ["Music", "Sports", "Arts & Theatre"];

function normalizeEventParams(params: URLSearchParams) {
  const next = new URLSearchParams();
  for (const [key, maxLength] of [
    ["q", 200],
    ["city", 100],
  ] as const) {
    const value = params.get(key)?.slice(0, maxLength).trim();
    if (value) next.set(key, value);
  }
  const category = params.get("category");
  if (category && eventCategories.includes(category))
    next.set("category", category);
  if (params.get("sort") === "price") next.set("sort", "price");
  for (const key of ["from", "to"]) {
    const value = params.get(key);
    if (!value) continue;
    try {
      eventDateRange(value, "");
      next.set(key, value);
    } catch {
      // Ignore malformed direct URL dates. Valid reversed ranges remain editable.
    }
  }
  const offset = params.get("offset") ?? "";
  if (/^\d+$/.test(offset) && Number(offset) > 0 && Number(offset) <= 1000000)
    next.set("offset", String(Number(offset)));
  return next;
}

export function CatalogPage({ movies = false }: { movies?: boolean }) {
  const [rawParams, setParams] = useSearchParams();
  const params = movies ? rawParams : normalizeEventParams(rawParams);
  const canonical = params.toString();
  const rawSearch = rawParams.toString();
  useEffect(() => {
    if (canonical !== rawSearch) setParams(canonical, { replace: true });
  }, [canonical, rawSearch, setParams]);
  const queryText = params.get("q") ?? "";
  const city = params.get("city") ?? "";
  const [cityDraft, setCityDraft] = useState(city);
  const [draft, setDraft] = useState(params.get("q") ?? "");
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  let dates: { start?: string; end?: string } = {},
    dateError = "";
  try {
    if (!movies) dates = eventDateRange(from, to);
  } catch (error) {
    dateError = (error as Error).message;
  }
  useEffect(() => {
    setDraft(queryText);
    setCityDraft(city);
  }, [queryText, city]);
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
        ...dates,
        offset,
        limit: 20,
      };
  const path = `/${movies ? "movies" : "events"}${query(filters)}`;
  const result = useResource<Page<Movie> | Page<EventSummary>>(
    dateError ? null : path,
    (signal) => api(path, { signal }),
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
          const next = new URLSearchParams(params);
          for (const [key, value] of [
            ["q", draft],
            ...(movies ? [] : [["city", cityDraft]]),
          ]) {
            if (value.trim()) next.set(key, value.trim());
            else next.delete(key);
          }
          next.delete("offset");
          setParams(movies ? next : normalizeEventParams(next));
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
                autoComplete="off"
                value={cityDraft}
                maxLength={100}
                onChange={(e) => setCityDraft(e.target.value)}
              />
            </label>
            <label>
              From date
              <input
                type="date"
                value={from}
                aria-invalid={Boolean(dateError)}
                onChange={(e) => update("from", e.target.value)}
              />
            </label>
            <label>
              To date
              <input
                type="date"
                value={to}
                aria-invalid={Boolean(dateError)}
                onChange={(e) => update("to", e.target.value)}
              />
            </label>
            <label>
              Category
              <select
                value={params.get("category") ?? ""}
                onChange={(e) => update("category", e.target.value)}
              >
                <option value="">All categories</option>
                {eventCategories.map((category) => (
                  <option key={category}>{category}</option>
                ))}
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
            setCityDraft("");
            setParams({});
          }}
        >
          Clear filters
        </Button>
      </form>
      {!movies && (
        <p className="fine-print">
          Date filters use America/New_York local days.
        </p>
      )}
      {dateError && <p role="alert">{dateError}</p>}
      <RequestState {...result} />
      {result.data && (
        <>
          <p className="results-toolbar" role="status">
            {result.data.total} {movies ? "movies" : "events"}
          </p>
          <div className={`events-grid ${movies ? "movies-grid" : ""}`}>
            {movies
              ? (result.data.items as Movie[]).map((movie) => (
                  <MovieTile key={movie.id} movie={movie} showSave />
                ))
              : (result.data.items as EventSummary[]).map((event) => (
                  <EventTile
                    key={event.id}
                    event={event}
                    returnSearch={canonical}
                  />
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
  if (!Number.isFinite(Date.parse(starts))) return false;
  if (!tba) return Date.parse(starts) > Date.now();
  const formatter = new Intl.DateTimeFormat("sv-SE", {
    timeZone: safeTimezone(timezone, true),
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
      (!sources.length || sources.some((source) => source.available))
    );
  });
  return { event, offers };
}
export function ApiEventPage() {
  const { eventId } = useParams();
  const { state } = useLocation();
  const search =
    typeof state?.eventCatalogSearch === "string"
      ? normalizeEventParams(
          new URLSearchParams(state.eventCatalogSearch),
        ).toString()
      : "";
  const result = useResource(`event:${eventId}`, (signal) =>
    eventOffers(id(eventId), signal),
  );
  const data = result.data;
  return (
    <div className="container page-section">
      <Link className="back-link" to={{ pathname: "/", search }}>
        {search ? "Back to filtered events" : "All events"}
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
          <BookingEntry eventId={data.event.id} />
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
                Stored provider prices are separate from local ticket inventory.
                Local booking availability is shown separately above.
              </p>
              {data.offers.map((price) => (
                <Offer key={price.listing_id} price={price} />
              ))}
              {!data.offers.length && (
                <p>
                  No available provider prices. Local ticket availability is
                  separate; you can still set a price alert.
                </p>
              )}
              <ul aria-label="Provider status">
                {data.event.sources
                  .filter(
                    (source) =>
                      !data.offers.some(
                        (price) => price.source === source.source,
                      ),
                  )
                  .map((source) => (
                    <li key={`${source.source}:${source.external_id}`}>
                      {source.source} ·{" "}
                      {source.available ? "Price unavailable" : "Not selling"}
                      {source.current_price && (
                        <>
                          {" "}
                          · Last recorded:{" "}
                          {money(
                            source.current_price.min_price,
                            source.current_price.currency,
                          )}
                        </>
                      )}
                    </li>
                  ))}
              </ul>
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
  let validated: ReturnType<typeof movieShowtimeFilters> | undefined;
  let filterError = "";
  try {
    validated = movieShowtimeFilters(params);
  } catch (error) {
    filterError = (error as Error).message;
  }
  const canonical = new URLSearchParams();
  if (validated?.zip) canonical.set("zip", validated.zip);
  if (validated?.day) canonical.set("day", validated.day);
  if (validated && validated.radius_miles !== 25)
    canonical.set("radius_miles", String(validated.radius_miles));
  const canonicalSearch = canonical.toString();
  useEffect(() => {
    if (!filterError && params.toString() !== canonicalSearch)
      setParams(canonicalSearch, { replace: true });
  }, [canonicalSearch, filterError, params, setParams]);
  const filters = query({ ...validated, limit: 200 });
  const shows = useResource(
    filterError ? null : `showtimes:${movieId}:${filters}`,
    (signal) =>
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
                  step="any"
                  defaultValue={
                    validated?.radius_miles ??
                    params.get("radius_miles") ??
                    "25"
                  }
                />
              </label>
              <Button type="submit">Find showtimes</Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => setParams({})}
              >
                Clear showtime filters
              </Button>
            </form>
            <p className="fine-print">
              Without a day, the next seven days are shown. ZIP codes must match
              a known theater or venue. Results are limited to 200 showtimes;
              use a day or ZIP to narrow them.
            </p>
            <RequestState {...shows} />
            {filterError && (
              <p role="alert">
                {filterError} Correct the filters or choose Clear showtime
                filters.
              </p>
            )}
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
                  />
                ) : (
                  <p>Price unavailable</p>
                )}
                {show.booking_event_id !== null && (
                  <div className="booking-screening">
                    <Button
                      role="link"
                      nativeButton={false}
                      render={
                        <Link
                          to={`/book/events/${id(show.booking_event_id)}`}
                        />
                      }
                    >
                      Choose local tickets
                    </Button>
                    <p className="fine-print">
                      Availability checked on the next screen.
                    </p>
                  </div>
                )}
                {show.booking_event_id === null && (
                  <p className="fine-print">
                    Discovery only · no local booking configured for this
                    showing.
                  </p>
                )}
              </article>
            ))}
          </section>
        </>
      )}
    </div>
  );
}
