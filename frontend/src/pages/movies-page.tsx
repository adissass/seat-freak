import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Skeleton } from "@/components/ui/skeleton";
import { MovieCard } from "@/components/movies/movie-card";
import { PageState } from "@/components/page-state";
import { LoadError } from "@/components/movies/load-error";
import { allGenres } from "@/data/movies";
import { listMovies } from "@/data/movie-source";
import { useAsync } from "@/lib/use-async";

export function MovieGridSkeleton() {
  return (
    <div className="demo-movies-grid" aria-busy="true" aria-label="Loading movies">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="movie-card">
          <Skeleton className="movie-poster" />
          <Skeleton className="h-6 w-3/4" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      ))}
    </div>
  );
}

export function MoviesPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const genre = params.get("genre") ?? "all";
  const [draft, setDraft] = useState(q);
  useEffect(() => setDraft(q), [q]);
  const result = useAsync(() => listMovies({ q, genre }), `${q}|${genre}`);

  function update(key: string, value: string) {
    const next = new URLSearchParams(window.location.search);
    if (value && value !== "all") next.set(key, value);
    else next.delete(key);
    setParams(next, { preventScrollReset: true });
  }

  return (
    <section className="container page-section">
      <div className="section-heading">
        <div>
          <h1>Now showing. Nearby.</h1>
          <p>Find a movie, then compare showtimes at theaters near you.</p>
        </div>
        <Badge variant="outline">Fictional lineup</Badge>
      </div>
      <form
        aria-label="Find movies"
        onSubmit={(e) => {
          e.preventDefault();
          update("q", draft);
        }}
      >
        <FieldGroup className="search-fields">
          <Field>
            <FieldLabel htmlFor="movie-search">Search movies</FieldLabel>
            <Input id="movie-search" type="search" placeholder="Movie title" value={draft} onChange={(e) => setDraft(e.target.value)} />
          </Field>
          <Field>
            <FieldLabel htmlFor="genre">Genre</FieldLabel>
            <NativeSelect id="genre" value={genre} onChange={(e) => update("genre", e.target.value)}>
              <NativeSelectOption value="all">All genres</NativeSelectOption>
              {allGenres.map((g) => (
                <NativeSelectOption key={g} value={g}>
                  {g}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Button type="submit">
            <Search data-icon="inline-start" />
            Find movies
          </Button>
        </FieldGroup>
      </form>
      <div className="results-toolbar">
        <span role="status">
          {result.status === "ready"
            ? `${result.data.length} ${result.data.length === 1 ? "movie" : "movies"}${q ? ` matching “${q}”` : ""}`
            : result.status === "loading"
              ? "Loading movies…"
              : ""}
        </span>
      </div>
      {result.status === "loading" && <MovieGridSkeleton />}
      {result.status === "error" && <LoadError what="movies" onRetry={result.retry} />}
      {result.status === "ready" &&
        (result.data.length ? (
          <div className="demo-movies-grid">
            {result.data.map((movie) => (
              <MovieCard key={movie.id} movie={movie} />
            ))}
          </div>
        ) : (
          <PageState
            title="No movies match that search."
            description="Try another title or genre."
            action={
              <Button
                variant="outline"
                onClick={() => {
                  setDraft("");
                  setParams({});
                }}
              >
                Clear filters
              </Button>
            }
          />
        ))}
      <p className="catalog-note">
        Movies, showtimes and prices are illustrative demo fixtures. Prices are estimates, not seller quotes.
      </p>
    </section>
  );
}
