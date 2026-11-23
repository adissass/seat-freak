import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, Search, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EventCard } from "@/components/events/event-card";
import { SellerComparison } from "@/components/events/seller-comparison";
import { LoadError } from "@/components/load-error";
import { PageState } from "@/components/page-state";
import { events, formatMoney } from "@/data/events";
import { DEFAULT_TIMEZONE, eventWhen, fixtureViews } from "@/data/catalog";
import { API_CATEGORIES, PAGE_SIZE, listApiEvents, type EventQuery } from "@/data/event-api";
import { isApiMode } from "@/lib/config";
import { useDemo } from "@/lib/demo-context";
import { useAsync } from "@/lib/use-async";
import { zonedDayStart } from "@/lib/dates";

const DEMO_CATEGORIES = ["Music", "Sports", "Theatre"];
type Sort = EventQuery["sort"];
type Filters = { city: string; from: string; to: string };
const NO_FILTERS: Filters = { city: "", from: "", to: "" };

export function DiscoverPage({ savedOnly = false }: { savedOnly?: boolean }) {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const category = params.get("category") ?? "all";
  const sort: Sort = params.get("sort") === "price" ? "price" : "date";
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [filterDraft, setFilterDraft] = useState<Filters>(NO_FILTERS);
  const dateError = filterDraft.from && filterDraft.to && filterDraft.to < filterDraft.from ? "End date must be on or after the start date." : "";

  function updateParam(key: string, value: string) {
    const next = new URLSearchParams(window.location.search);
    if (value && value !== "all" && value !== "date") next.set(key, value);
    else next.delete(key);
    setParams(next, { preventScrollReset: true });
  }
  function clearAll() {
    setDraft("");
    setFilters(NO_FILTERS);
    setFilterDraft(NO_FILTERS);
    setParams({});
  }
  const categories = isApiMode ? API_CATEGORIES : DEMO_CATEGORIES;

  return (
    <>
      {!savedOnly && <Hero />}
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
          <Badge variant="outline">{isApiMode ? "Live catalog" : "Fictional lineup"}</Badge>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (dateError) return;
            updateParam("q", draft);
            setFilters(filterDraft);
          }}
          aria-label="Find events"
        >
          <FieldGroup className="search-fields">
            <Field>
              <FieldLabel htmlFor="event-search">Search events or places</FieldLabel>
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
              <NativeSelect id="category" value={category} onChange={(e) => updateParam("category", e.target.value)}>
                <NativeSelectOption value="all">All events</NativeSelectOption>
                {categories.map((c) => (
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
          {isApiMode && (
            <FieldGroup className="search-fields search-filters">
              <Field>
                <FieldLabel htmlFor="event-city">City</FieldLabel>
                <Input
                  id="event-city"
                  placeholder="Any city"
                  value={filterDraft.city}
                  onChange={(e) => setFilterDraft({ ...filterDraft, city: e.target.value })}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="event-from">From</FieldLabel>
                <Input
                  id="event-from"
                  type="date"
                  value={filterDraft.from}
                  onChange={(e) => setFilterDraft({ ...filterDraft, from: e.target.value })}
                />
              </Field>
              <Field data-invalid={dateError ? true : undefined}>
                <FieldLabel htmlFor="event-to">To</FieldLabel>
                <Input
                  id="event-to"
                  type="date"
                  value={filterDraft.to}
                  aria-invalid={dateError ? true : undefined}
                  aria-describedby={dateError ? "event-to-error" : undefined}
                  onChange={(e) => setFilterDraft({ ...filterDraft, to: e.target.value })}
                />
                {dateError && <FieldError id="event-to-error">{dateError}</FieldError>}
              </Field>
            </FieldGroup>
          )}
        </form>
        {isApiMode ? (
          <ApiResults
            query={query}
            category={category}
            sort={sort}
            filters={filters}
            onSort={(value) => updateParam("sort", value)}
            onClear={clearAll}
          />
        ) : (
          <DemoResults
            savedOnly={savedOnly}
            query={query}
            category={category}
            sort={sort}
            onSort={(value) => updateParam("sort", value)}
            onClear={clearAll}
          />
        )}
        <p className="catalog-note">
          {isApiMode
            ? "Events come from the Seat Freak API. Times use each event’s own timezone. Prices are stored provider prices or labelled seed estimates, not fee-inclusive quotes or local ticket stock."
            : "All events and prices are illustrative. Dates shown in Eastern Time. Prices exclude unverified seller fees."}
        </p>
      </section>
    </>
  );
}

function Hero() {
  return (
    <>
      <section className="home-hero">
        <div className={isApiMode ? "container" : "container home-hero-grid"}>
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
          {!isApiMode && <FeaturedDemo />}
        </div>
      </section>
      <div className="brand-band">
        <div className="container">
          <span>A little obsessive about a good night out.</span>
          <span>Music. Sports. Theatre.</span>
        </div>
      </div>
    </>
  );
}

function FeaturedDemo() {
  const featured = events[0];
  const [listingId, setListingId] = useState(featured.listings[0].id);
  const when = eventWhen(fixtureViews[0]);
  return (
    <section className="featured-comparison" aria-label="Featured demo event">
      <div className="featured-heading">
        <h2>{featured.name}</h2>
        <Badge variant="secondary">Demo event</Badge>
      </div>
      <p className="featured-date">
        {when.date} · {when.time}
        <br />
        {featured.venue}
      </p>
      <SellerComparison event={featured} value={listingId} onChange={setListingId} />
      <Button
        variant="secondary"
        className="w-full"
        render={<Link to={`/events/${featured.id}?listing=${listingId}`} />}
        nativeButton={false}
      >
        Choose {formatMoney(featured.listings.find((l) => l.id === listingId)!.priceCents)} ticket
        <ArrowRight data-icon="inline-end" />
      </Button>
    </section>
  );
}

function SortControl({ sort, onSort }: { sort: Sort; onSort: (value: string) => void }) {
  return (
    <div className="sort-control">
      <SlidersHorizontal aria-hidden="true" />
      <label htmlFor="sort">Sort by</label>
      <NativeSelect id="sort" value={sort} onChange={(e) => onSort(e.target.value)}>
        <NativeSelectOption value="date">Date: soonest</NativeSelectOption>
        <NativeSelectOption value="price">Price: lowest</NativeSelectOption>
      </NativeSelect>
    </div>
  );
}

type ResultsProps = { query: string; category: string; sort: Sort; onSort: (value: string) => void; onClear: () => void };

function DemoResults({ savedOnly, query, category, sort, onSort, onClear }: ResultsProps & { savedOnly: boolean }) {
  const { saved } = useDemo();
  const filtered = fixtureViews
    .filter(
      (event) =>
        (!savedOnly || saved.has(event.key)) &&
        (category === "all" || event.category === category) &&
        `${event.name} ${event.venue} ${event.city}`.toLowerCase().includes(query.trim().toLowerCase()),
    )
    .sort((a, b) =>
      sort === "price" ? a.fromPrice!.minor - b.fromPrice!.minor : Date.parse(a.startsAt) - Date.parse(b.startsAt),
    );
  const nothingSaved = savedOnly && saved.size === 0;
  return (
    <>
      <div className="results-toolbar">
        <span role="status">
          {filtered.length} {filtered.length === 1 ? "event" : "events"}
          {query && ` matching “${query}”`}
        </span>
        <SortControl sort={sort} onSort={onSort} />
      </div>
      {filtered.length ? (
        <div className="events-grid">
          {filtered.map((event) => (
            <EventCard key={event.key} event={event} />
          ))}
        </div>
      ) : (
        <PageState
          title={nothingSaved ? "Nothing saved. Yet." : "No events match that search."}
          description={
            nothingSaved
              ? "Save an event that catches your eye. You can compare your options here later."
              : "Try another name, venue, or category."
          }
          action={
            nothingSaved ? (
              <Button render={<Link to="/" />} nativeButton={false}>
                Explore events
                <ArrowRight data-icon="inline-end" />
              </Button>
            ) : (
              <Button variant="outline" onClick={onClear}>
                Clear filters
              </Button>
            )
          }
        />
      )}
    </>
  );
}

function ApiResults({ query, category, sort, filters, onSort, onClear }: ResultsProps & { filters: Filters }) {
  const base = {
    q: query,
    category,
    city: filters.city,
    start: filters.from ? zonedDayStart(filters.from, DEFAULT_TIMEZONE) : null,
    end: filters.to ? zonedDayStart(filters.to, DEFAULT_TIMEZONE, 1) : null,
    sort,
  };
  const filterKey = JSON.stringify(base);
  const [paging, setPaging] = useState({ key: filterKey, page: 0 });
  const page = paging.key === filterKey ? paging.page : 0;
  const result = useAsync((signal) => listApiEvents({ ...base, page }, signal), `${filterKey}|${page}`);
  const goTo = (next: number) => {
    setPaging({ key: filterKey, page: next });
    document.getElementById("events")?.scrollIntoView({ block: "start" });
  };

  return (
    <>
      <div className="results-toolbar">
        <span role="status">
          {result.status === "ready"
            ? resultSummary(result.data.total, result.data.offset, result.data.items.length, query)
            : result.status === "loading"
              ? "Loading events…"
              : ""}
        </span>
        <SortControl sort={sort} onSort={onSort} />
      </div>
      {result.status === "loading" && (
        <div className="events-grid" aria-busy="true" aria-label="Loading events">
          {[0, 1, 2].map((i) => (
            <div key={i}>
              <Skeleton className="event-poster" />
              <Skeleton className="mt-4 h-6 w-3/4" />
              <Skeleton className="mt-2 h-4 w-1/2" />
            </div>
          ))}
        </div>
      )}
      {result.status === "error" && <LoadError what="events" error={result.error} onRetry={result.retry} />}
      {result.status === "ready" &&
        (result.data.items.length ? (
          <>
            <div className="events-grid">
              {result.data.items.map((event) => (
                <EventCard key={event.key} event={event} canSave={false} />
              ))}
            </div>
            {result.data.total > PAGE_SIZE && (
              <nav className="pagination" aria-label="Event pages">
                <Button variant="outline" disabled={page === 0} onClick={() => goTo(page - 1)}>
                  <ArrowLeft data-icon="inline-start" />
                  Previous
                </Button>
                <span>
                  Page {page + 1} of {Math.ceil(result.data.total / PAGE_SIZE)}
                </span>
                <Button
                  variant="outline"
                  disabled={(page + 1) * PAGE_SIZE >= result.data.total}
                  onClick={() => goTo(page + 1)}
                >
                  Next
                  <ArrowRight data-icon="inline-end" />
                </Button>
              </nav>
            )}
          </>
        ) : (
          <PageState
            title={page > 0 ? "No more events here." : "No events match that search."}
            description="Try another name, city, category or dates."
            action={
              <Button variant="outline" onClick={onClear}>
                Clear filters
              </Button>
            }
          />
        ))}
    </>
  );
}

function resultSummary(total: number, offset: number, shown: number, query: string) {
  const matching = query ? ` matching “${query}”` : "";
  if (total <= shown) return `${total} ${total === 1 ? "event" : "events"}${matching}`;
  return `${offset + 1}–${offset + shown} of ${total} events${matching}`;
}
