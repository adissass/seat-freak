import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, CalendarDays, Clock, Search, Tags } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { MoviePoster } from "@/components/movies/movie-poster";
import { ShowtimeList } from "@/components/movies/showtime-list";
import { LoadError } from "@/components/movies/load-error";
import { PageState } from "@/components/page-state";
import {
  RADIUS_OPTIONS,
  SHOWTIME_DAYS,
  SHOWTIME_TIMEZONE_LABEL,
  formatCalendarDate,
  formatRuntime,
  localDay,
  type Movie,
} from "@/data/movies";
import { findShowtimes, getMovie } from "@/data/movie-source";
import { useAsync } from "@/lib/use-async";

const DEFAULT_ZIP = "24060";
const DEFAULT_RADIUS = 25;
const ZIP_PATTERN = /^\d{5}$/;

export function MoviePage() {
  const { movieId } = useParams();
  const movie = useAsync(() => getMovie(movieId), movieId ?? "");
  if (movie.status === "loading")
    return (
      <div className="container page-section" aria-busy="true" aria-label="Loading movie">
        <Skeleton className="h-12 w-1/2" />
        <div className="event-detail-grid">
          <Skeleton className="movie-poster movie-poster-large" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    );
  if (movie.status === "error")
    return (
      <div className="container page-section">
        <LoadError what="movie details" onRetry={movie.retry} />
      </div>
    );
  if (!movie.data) return <MovieNotFound />;
  return <MovieDetail movie={movie.data} />;
}

function MovieDetail({ movie }: { movie: Movie }) {
  return (
    <div className="container page-section">
      <Link to="/movies" className="back-link">
        <ArrowLeft aria-hidden="true" />
        All movies
      </Link>
      <div className="event-page-heading">
        <div>
          <h1>{movie.title}</h1>
          <div className="event-badges">
            {movie.genres.map((genre) => (
              <Badge key={genre} variant="outline">
                {genre}
              </Badge>
            ))}
            <Badge variant="secondary">Demo movie</Badge>
          </div>
        </div>
      </div>
      <div className="movie-detail-grid">
        <div>
          <MoviePoster movie={movie} large />
          <dl className="event-facts movie-facts">
            <div>
              <dt>
                <CalendarDays aria-hidden="true" />
                Release
              </dt>
              <dd>{movie.releaseDate ? formatCalendarDate(movie.releaseDate) : "Not announced"}</dd>
            </div>
            <div>
              <dt>
                <Clock aria-hidden="true" />
                Runtime
              </dt>
              <dd>{movie.runtimeMinutes ? formatRuntime(movie.runtimeMinutes) : "Not listed"}</dd>
            </div>
            <div>
              <dt>
                <Tags aria-hidden="true" />
                Genres
              </dt>
              <dd>{movie.genres.length ? movie.genres.join(", ") : "Not listed"}</dd>
            </div>
          </dl>
          <Separator />
          <section className="about-event">
            <h2>The story.</h2>
            <p>{movie.overview ?? "No synopsis yet."}</p>
            <p className="fine-print">This is a fictional movie for the frontend preview.</p>
          </section>
        </div>
        <NearbyShowtimes movie={movie} />
      </div>
    </div>
  );
}

function NearbyShowtimes({ movie }: { movie: Movie }) {
  const [params, setParams] = useSearchParams();
  const zip = params.get("zip") ?? DEFAULT_ZIP;
  const radius = parseRadius(params.get("radius"));
  const days = Array.from({ length: SHOWTIME_DAYS }, (_, i) => localDay(i));
  const day = days.includes(params.get("day") ?? "") ? params.get("day")! : days[0];
  const [zipDraft, setZipDraft] = useState(zip);
  useEffect(() => setZipDraft(zip), [zip]);
  const zipInvalid = zipDraft !== "" && !ZIP_PATTERN.test(zipDraft);
  const result = useAsync(
    () => findShowtimes({ movieId: movie.id, zip, radiusMiles: radius, day }),
    `${movie.id}|${zip}|${radius}|${day}`,
  );

  function update(values: Record<string, string>) {
    // Start from the live URL: React Router's updater sees the last render, so quick successive changes would drop one.
    const next = new URLSearchParams(window.location.search);
    for (const [key, value] of Object.entries(values)) next.set(key, value);
    setParams(next, { replace: true, preventScrollReset: true });
  }

  return (
    <section className="comparison-panel showtimes-panel" aria-labelledby="showtimes-heading">
      <h2 id="showtimes-heading">Showtimes near you.</h2>
      <p>Pick a ZIP code, distance and day. Times are shown in Eastern Time ({SHOWTIME_TIMEZONE_LABEL}).</p>
      <form
        aria-label="Showtime filters"
        onSubmit={(e) => {
          e.preventDefault();
          if (ZIP_PATTERN.test(zipDraft)) update({ zip: zipDraft });
        }}
      >
        <FieldGroup className="showtime-filters">
          <Field data-invalid={zipInvalid || undefined}>
            <FieldLabel htmlFor="showtime-zip">ZIP code</FieldLabel>
            <div className="zip-input">
              <Input
                id="showtime-zip"
                inputMode="numeric"
                autoComplete="postal-code"
                maxLength={5}
                value={zipDraft}
                aria-invalid={zipInvalid || undefined}
                aria-describedby={zipInvalid ? "showtime-zip-error" : undefined}
                onChange={(e) => setZipDraft(e.target.value.trim())}
              />
              <Button type="submit" variant="outline" aria-label="Update ZIP code">
                <Search />
              </Button>
            </div>
            {zipInvalid && <FieldError id="showtime-zip-error">Enter a 5-digit ZIP code.</FieldError>}
          </Field>
          <Field>
            <FieldLabel htmlFor="showtime-radius">Distance</FieldLabel>
            <NativeSelect id="showtime-radius" value={String(radius)} onChange={(e) => update({ radius: e.target.value })}>
              {RADIUS_OPTIONS.map((miles) => (
                <NativeSelectOption key={miles} value={String(miles)}>
                  Within {miles} miles
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field>
            <FieldLabel htmlFor="showtime-day">Day</FieldLabel>
            <NativeSelect id="showtime-day" value={day} onChange={(e) => update({ day: e.target.value })}>
              {days.map((d, i) => (
                <NativeSelectOption key={d} value={d}>
                  {i === 0 ? "Today, " : i === 1 ? "Tomorrow, " : ""}
                  {formatCalendarDate(d, { weekday: "short", month: "short", day: "numeric" })}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
        </FieldGroup>
      </form>
      <div className="showtime-results" aria-live="polite">
        {result.status === "loading" && (
          <div aria-busy="true" aria-label="Loading showtimes" className="showtime-skeleton">
            <Skeleton className="h-6 w-1/2" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        )}
        {result.status === "error" && <LoadError what="showtimes" onRetry={result.retry} />}
        {result.status === "ready" && result.data.kind === "unknown-zip" && (
          <Alert>
            <AlertTitle>We don’t have showtimes near {result.data.zip} yet.</AlertTitle>
            <AlertDescription>
              This demo covers{" "}
              {result.data.supported.map((o) => `${o.zip} (${o.label})`).join(", ")}.
            </AlertDescription>
            <Button variant="outline" size="sm" onClick={() => update({ zip: DEFAULT_ZIP })}>
              Use {DEFAULT_ZIP} (Blacksburg)
            </Button>
          </Alert>
        )}
        {result.status === "ready" && result.data.kind === "ok" && (
          <>
            <p className="showtime-summary" role="status">
              {result.data.theaters.length
                ? showtimeSummary(result.data.theaters.reduce((n, t) => n + t.showtimes.length, 0), result.data.theaters.length, result.data.origin.label)
                : `No showtimes within ${radius} miles of ${result.data.origin.label} on ${formatCalendarDate(day, { weekday: "short", month: "short", day: "numeric" })}.`}
            </p>
            {result.data.theaters.length ? (
              <ShowtimeList theaters={result.data.theaters} />
            ) : (
              radius < RADIUS_OPTIONS[RADIUS_OPTIONS.length - 1] && (
                <Button variant="outline" onClick={() => update({ radius: String(RADIUS_OPTIONS[RADIUS_OPTIONS.length - 1]) })}>
                  Search within {RADIUS_OPTIONS[RADIUS_OPTIONS.length - 1]} miles
                </Button>
              )
            )}
          </>
        )}
      </div>
      <p className="fine-print">
        Illustrative showtimes. Prices are seed estimates, not seller quotes; “Price unavailable” means no estimate. No booking or
        payment.
      </p>
    </section>
  );
}

function parseRadius(value: string | null) {
  const miles = Number(value);
  return RADIUS_OPTIONS.includes(miles) ? miles : DEFAULT_RADIUS;
}

function showtimeSummary(showtimes: number, theaters: number, place: string) {
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
  return `${plural(showtimes, "showtime")} at ${plural(theaters, "theater")} near ${place}`;
}

export function MovieNotFound() {
  return (
    <div className="container page-section">
      <PageState
        title="This movie isn’t showing."
        description="We couldn’t find that movie in the demo lineup."
        action={
          <Button role="link" render={<Link to="/movies" />} nativeButton={false}>
            Browse movies
            <ArrowRight data-icon="inline-end" />
          </Button>
        }
      />
    </div>
  );
}
