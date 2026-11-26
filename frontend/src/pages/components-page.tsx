import { useState } from "react";
import { ArrowRight, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import {
  Field,
  FieldGroup,
  FieldLabel,
  FieldDescription,
} from "@/components/ui/field";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { EventCard } from "@/components/events/event-card";
import { SellerComparison } from "@/components/events/seller-comparison";
import { OrderSummary } from "@/components/events/order-summary";
import { PageState } from "@/components/page-state";
import { events } from "@/data/events";
import { MovieCard } from "@/components/movies/movie-card";
import { ShowtimeList } from "@/components/movies/showtime-list";
import { LoadError } from "@/components/movies/load-error";
import { MovieGridSkeleton } from "@/pages/movies-page";
import { movies, theaters, type Showtime } from "@/data/movies";
import type { TheaterShowtimes } from "@/data/movie-source";

const specimen = (id: string, time: string, format: Showtime["format"], priceCents: number | null) => ({
  id, movieId: "signal", theaterId: "grandin", day: 0, time, format, priceCents, theater: theaters[2], miles: 26.4, date: "2026-11-20",
});
const SPECIMEN_SHOWTIMES: TheaterShowtimes[] = [
  { theater: theaters[2], miles: 26.4, showtimes: [specimen("spec-1", "19:00", "standard", 1000), specimen("spec-2", "21:45", "imax", null)] },
];

export function ComponentsPage() {
  const [seller, setSeller] = useState(events[0].listings[0].id);
  const [quantity, setQuantity] = useState(2);
  const [feedback, setFeedback] = useState("");
  const listing = events[0].listings.find((l) => l.id === seller)!;
  return (
    <div className="container page-section component-library">
      <div className="section-heading">
        <div>
          <h1>
            Same DNA.
            <br />
            Every screen.
          </h1>
          <p>
            The Seat Freak component library. Real React components, shared
            across the demo.
          </p>
        </div>
        <Badge variant="secondary">Record Store Index</Badge>
      </div>
      <section className="library-section">
        <h2>The essentials.</h2>
        <p>
          Brand tokens, local type, and shadcn controls with a Seat Freak
          finish.
        </p>
        <div className="library-palette">
          <div className="swatch-blue">
            Electric blue<span>#2346EA</span>
          </div>
          <div className="swatch-orange">
            Hot orange<span>#FF794A</span>
          </div>
          <div className="swatch-paper">
            Off white<span>#F2F3EE</span>
          </div>
          <div className="swatch-ink">
            Almost black<span>#202222</span>
          </div>
        </div>
        <div className="library-grid">
          <div>
            <h3>Actions</h3>
            <div className="component-row">
              <Button
                onClick={() => setFeedback("Primary action preview clicked.")}
              >
                Choose tickets
                <ArrowRight data-icon="inline-end" />
              </Button>
              <Button
                variant="secondary"
                onClick={() => setFeedback("Emphasis action preview clicked.")}
              >
                Emphasis
              </Button>
              <Button
                variant="outline"
                onClick={() => setFeedback("Secondary action preview clicked.")}
              >
                Secondary
              </Button>
              <Button disabled>Unavailable</Button>
            </div>
            <p className="feedback" role="status">
              {feedback}
            </p>
            <h3>Labels</h3>
            <div className="component-row">
              <Badge>Music</Badge>
              <Badge variant="secondary">Demo event</Badge>
              <Badge variant="outline">General admission</Badge>
            </div>
          </div>
          <div>
            <h3>Form controls</h3>
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="library-search">Search events</FieldLabel>
                <Input
                  id="library-search"
                  placeholder="Artist, event, venue, or city"
                />
                <FieldDescription>
                  Visible labels stay useful after you start typing.
                </FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="library-quantity">
                  Ticket quantity
                </FieldLabel>
                <NativeSelect
                  id="library-quantity"
                  value={quantity}
                  onChange={(e) => setQuantity(Number(e.target.value))}
                >
                  {[1, 2, 3, 4].map((n) => (
                    <NativeSelectOption key={n} value={n}>
                      {n} {n === 1 ? "ticket" : "tickets"}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            </FieldGroup>
          </div>
        </div>
      </section>
      <section className="library-section">
        <h2>Made for a good night out.</h2>
        <p>
          Product components compose the smaller primitives. Change a seller or
          quantity to see the shared summary respond.
        </p>
        <div className="library-grid product-previews">
          <EventCard event={events[0]} />
          <div>
            <SellerComparison
              event={events[0]}
              value={seller}
              onChange={setSeller}
            />
          </div>
        </div>
        <div className="library-summary">
          <OrderSummary listing={listing} quantity={quantity} />
        </div>
      </section>
      <section className="library-section" aria-labelledby="library-movies">
        <h2 id="library-movies">Movies, too.</h2>
        <p>
          Movie cards fall back to a branded poster, and showtimes keep an unknown price visible instead of
          showing zero.
        </p>
        <div className="library-grid product-previews movie-previews">
          <MovieCard movie={movies[1]} />
          <MovieCard movie={movies[5]} />
          <div>
            <ShowtimeList theaters={SPECIMEN_SHOWTIMES} />
          </div>
        </div>
        <Tabs defaultValue="movies-loading">
          <TabsList aria-label="Movie state previews">
            <TabsTrigger value="movies-loading">Movie grid placeholder</TabsTrigger>
            <TabsTrigger value="movies-error">Showtimes failure</TabsTrigger>
          </TabsList>
          <TabsContent value="movies-loading">
            <MovieGridSkeleton />
          </TabsContent>
          <TabsContent value="movies-error">
            <LoadError what="showtimes" onRetry={() => setFeedback("Retry requested (specimen).")} />
          </TabsContent>
        </Tabs>
      </section>
      <section className="library-section">
        <h2>The less glamorous states.</h2>
        <p>
          Reusable feedback when the lineup is loading, empty, or unavailable.
        </p>
        <Tabs defaultValue="empty">
          <TabsList aria-label="Interface state previews">
            <TabsTrigger value="empty">Empty</TabsTrigger>
            <TabsTrigger value="loading">Loading</TabsTrigger>
            <TabsTrigger value="error">Error</TabsTrigger>
          </TabsList>
          <TabsContent value="empty">
            <PageState
              title="Nothing saved. Yet."
              description="Find something you like and save it for later."
            />
          </TabsContent>
          <TabsContent value="loading">
            <div
              role="status"
              aria-label="Loading event preview"
              className="loading-preview"
            >
              <Skeleton className="h-48 w-full" />
              <Skeleton className="h-6 w-2/3" />
              <Skeleton className="h-4 w-1/2" />
              <span className="sr-only">Loading event options</span>
            </div>
          </TabsContent>
          <TabsContent value="error">
            <Alert variant="destructive">
              <Info aria-hidden="true" />
              <AlertTitle>We couldn’t load these tickets.</AlertTitle>
              <AlertDescription>
                Check your connection and try again. Your selection is still
                here. This is an error-state specimen.
              </AlertDescription>
            </Alert>
          </TabsContent>
        </Tabs>
      </section>
    </div>
  );
}
