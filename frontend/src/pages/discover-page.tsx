import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowRight, Search, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import {
  NativeSelect,
  NativeSelectOption,
} from "@/components/ui/native-select";
import { Badge } from "@/components/ui/badge";
import { EventCard } from "@/components/events/event-card";
import { SellerComparison } from "@/components/events/seller-comparison";
import { PageState } from "@/components/page-state";
import {
  events,
  lowestPrice,
  formatDate,
  formatTime,
  formatMoney,
} from "@/data/events";
import { useDemo } from "@/lib/demo-context";

export function DiscoverPage({ savedOnly = false }: { savedOnly?: boolean }) {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const category = params.get("category") ?? "all";
  const sort = params.get("sort") ?? "date";
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);
  const [featuredListing, setFeaturedListing] = useState(
    events[0].listings[0].id,
  );
  const { saved } = useDemo();
  function updateParam(key: string, value: string) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value && value !== "all" && value !== "date") next.set(key, value);
        else next.delete(key);
        return next;
      },
      { preventScrollReset: true },
    );
  }
  const filtered = events
    .filter(
      (event) =>
        (!savedOnly || saved.has(event.id)) &&
        (category === "all" || event.category === category) &&
        `${event.name} ${event.venue} ${event.city}`
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort((a, b) =>
      sort === "price"
        ? lowestPrice(a) - lowestPrice(b)
        : Date.parse(a.startsAt) - Date.parse(b.startsAt),
    );
  const featured = events[0];
  return (
    <>
      {!savedOnly && (
        <>
          <section className="home-hero">
            <div className="container home-hero-grid">
              <div>
                <h1>
                  GOOD NIGHTS.
                  <br />
                  BETTER
                  <br />
                  TICKETS.
                </h1>
                <p>
                  Find your event. Compare the options.
                  <br />
                  Make a night of it.
                </p>
                <a className="hero-explore" href="#events">
                  Find your next night <ArrowRight aria-hidden="true" />
                </a>
              </div>
              <section
                className="featured-comparison"
                aria-label="Featured demo event"
              >
                <div className="featured-heading">
                  <h2>{featured.name}</h2>
                  <Badge variant="secondary">Demo event</Badge>
                </div>
                <p className="featured-date">
                  {formatDate(featured.startsAt)} ·{" "}
                  {formatTime(featured.startsAt)} ET
                  <br />
                  {featured.venue}
                </p>
                <SellerComparison
                  event={featured}
                  value={featuredListing}
                  onChange={setFeaturedListing}
                />
                <Button
                  variant="secondary"
                  className="w-full"
                  render={
                    <Link
                      to={`/events/${featured.id}?listing=${featuredListing}`}
                    />
                  }
                  nativeButton={false}
                >
                  Choose{" "}
                  {formatMoney(
                    featured.listings.find((l) => l.id === featuredListing)!
                      .priceCents,
                  )}{" "}
                  ticket
                  <ArrowRight data-icon="inline-end" />
                </Button>
              </section>
            </div>
          </section>
          <div className="brand-band">
            <div className="container">
              <span>A little obsessive about a good night out.</span>
              <span>Music. Sports. Theatre.</span>
            </div>
          </div>
        </>
      )}
      <section id="events" className="container page-section">
        <div className="section-heading">
          <div>
            <h1 hidden={!savedOnly}>Your next-night shortlist.</h1>
            <h2 hidden={savedOnly}>Find your next night.</h2>
            <p>
              {savedOnly
                ? "Your saved events, all in one place. Kept for this session only."
                : "Live music, sports, and theatre. All in the mix."}
            </p>
          </div>
          <Badge variant="outline">Fictional lineup</Badge>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            updateParam("q", draft);
          }}
          aria-label="Find events"
        >
          <FieldGroup className="search-fields">
            <Field>
              <FieldLabel htmlFor="event-search">
                Search events or places
              </FieldLabel>
              <Input
                id="event-search"
                type="search"
                placeholder="Artist, event, venue, or city"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="category">Category</FieldLabel>
              <NativeSelect
                id="category"
                value={category}
                onChange={(e) => updateParam("category", e.target.value)}
              >
                <NativeSelectOption value="all">All events</NativeSelectOption>
                {["Music", "Sports", "Theatre"].map((c) => (
                  <NativeSelectOption key={c} value={c}>
                    {c}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Button type="submit">
              <Search data-icon="inline-start" />
              Find events
            </Button>
          </FieldGroup>
        </form>
        <div className="results-toolbar">
          <span role="status">
            {filtered.length} {filtered.length === 1 ? "event" : "events"}
            {query && ` matching “${query}”`}
          </span>
          <div className="sort-control">
            <SlidersHorizontal aria-hidden="true" />
            <label htmlFor="sort">Sort by</label>
            <NativeSelect
              id="sort"
              value={sort}
              onChange={(e) => updateParam("sort", e.target.value)}
            >
              <NativeSelectOption value="date">
                Date: soonest
              </NativeSelectOption>
              <NativeSelectOption value="price">
                Price: lowest
              </NativeSelectOption>
            </NativeSelect>
          </div>
        </div>
        {filtered.length ? (
          <div className="events-grid">
            {filtered.map((event) => (
              <EventCard key={event.id} event={event} />
            ))}
          </div>
        ) : (
          <PageState
            title={
              savedOnly && saved.size === 0
                ? "Nothing saved. Yet."
                : "No events match that search."
            }
            description={
              savedOnly && saved.size === 0
                ? "Save an event that catches your eye. You can compare your options here later."
                : "Try another name, venue, or category."
            }
            action={
              savedOnly && saved.size === 0 ? (
                <Button render={<Link to="/" />} nativeButton={false}>
                  Explore events
                  <ArrowRight data-icon="inline-end" />
                </Button>
              ) : (
                <Button
                  variant="outline"
                  onClick={() => {
                    setDraft("");
                    setParams({});
                  }}
                >
                  Clear filters
                </Button>
              )
            }
          />
        )}
        <p className="catalog-note">
          All events and prices are illustrative. Dates shown in Eastern Time.
          Prices exclude unverified seller fees.
        </p>
      </section>
    </>
  );
}
