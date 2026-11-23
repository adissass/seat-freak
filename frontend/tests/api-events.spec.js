import { test, expect } from "@playwright/test";

// Runs against the API-mode dev server. Every request to the placeholder API host is answered here.
const API = "http://api.seatfreak.test/api";

const summary = (over = {}) => ({
  id: 1,
  name: "Hokies vs. Cavaliers",
  starts_at: "2026-12-05T17:00:00Z",
  timezone: "America/New_York",
  time_tba: false,
  status: "scheduled",
  category: "Football",
  parent_category: "Sports",
  venue_name: "Lane Stadium",
  city: "Blacksburg",
  state: "VA",
  image_url: null,
  cheapest_price: 45.5,
  currency: "USD",
  cheapest_source: "ticketmaster",
  ...over,
});

const catalog = [
  summary(),
  summary({ id: 2, name: "Womens Basketball vs. Campbell", starts_at: "2026-12-13T05:00:00Z", timezone: null, time_tba: true, cheapest_price: null, currency: null, cheapest_source: null }),
  summary({ id: 3, name: "Midnight Bluegrass", starts_at: "2026-12-10T23:30:00Z", timezone: null, cheapest_price: 20, cheapest_source: "seed", image_url: `${API}/missing.png` }),
];

const pageOf = (items, { total = items.length, offset = 0 } = {}) => ({ total, limit: 12, offset, items });

const detail = (over = {}) => ({
  id: 7,
  name: "Hokies vs. Cavaliers",
  description: null,
  starts_at: "2026-11-28T05:00:00Z",
  time_tba: true,
  timezone: "America/New_York",
  status: "scheduled",
  category: "Football",
  parent_category: "Sports",
  image_url: null,
  venue: { id: 1, name: "Lane Stadium", address: "185 Beamer Way", city: "Blacksburg", state: "VA", postal_code: "24061", latitude: null, longitude: null },
  performers: [{ id: 1, name: "Virginia Tech Hokies", performer_type: "team", is_headliner: true }],
  sources: [
    { source: "seatgeek", external_id: "sg-1", url: "https://example.test/sg", sale_status: "soldout", available: false, fetched_at: "2026-11-20T12:00:00Z",
      current_price: { listing_id: 11, source: "seatgeek", min_price: 30, max_price: null, currency: "USD", url: null, fetched_at: "2026-11-20T12:00:00Z" } },
    { source: "ticketmaster", external_id: "tm-1", url: "https://example.test/tm", sale_status: "onsale", available: true, fetched_at: "2026-11-21T12:00:00Z",
      current_price: { listing_id: 12, source: "ticketmaster", min_price: 45.5, max_price: 90, currency: "USD", url: null, fetched_at: "2026-11-21T12:00:00Z" } },
    { source: "seed", external_id: "seed-1", url: null, sale_status: "unknown", available: true, fetched_at: "2026-11-21T12:00:00Z",
      current_price: { listing_id: 13, source: "seed", min_price: 52, max_price: null, currency: "USD", url: null, fetched_at: "2026-11-21T12:00:00Z" } },
  ],
  price_history: [
    { source: "seatgeek", min_price: 30, max_price: null, currency: "USD", fetched_at: "2026-11-20T12:00:00Z" },
    { source: "ticketmaster", min_price: 45.5, max_price: 90, currency: "USD", fetched_at: "2026-11-21T12:00:00Z" },
  ],
  ...over,
});

/** Routes all API calls to `handler(url)`; returns the list of requested URLs. */
async function mockApi(page, handler) {
  const requests = [];
  await page.route(`${API}/**`, async (route) => {
    const url = new URL(route.request().url());
    requests.push(url);
    const reply = await handler(url);
    if (reply === "abort") return route.abort("connectionrefused");
    const { status = 200, body, delay = 0 } = reply;
    if (delay) await new Promise((r) => setTimeout(r, delay));
    await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) }).catch(() => {});
  });
  return requests;
}

const eventRequests = (requests) => requests.filter((u) => u.pathname === "/api/events");
const lastParams = (requests) => Object.fromEntries(eventRequests(requests).at(-1).searchParams);
const cards = (p) => p.locator(".event-card");

test("lists API events with their own times, TBA, missing prices and estimates", async ({ page }, testInfo) => {
  const requests = await mockApi(page, (url) => (url.pathname === "/api/events" ? { body: pageOf(catalog) } : { status: 404, body: { detail: "Not Found" } }));
  await page.goto("/");
  await expect(cards(page)).toHaveCount(3);
  expect(lastParams(requests)).toEqual({ sort: "date", order: "asc", limit: "12", offset: "0" });

  const [timed, tba, utc] = [0, 1, 2].map((i) => cards(page).nth(i));
  await expect(timed.locator(".event-time")).toHaveText("Sat, Dec 5 · 12:00 PM ET");
  await expect(timed.locator(".price")).toHaveText("From $45.50 / ticket");
  await expect(tba.locator(".event-time")).toHaveText("Sun, Dec 13 · Time TBA");
  await expect(tba.locator(".price")).toHaveText("No current price");
  await expect(utc.locator(".event-time")).toHaveText("Thu, Dec 10 · 11:30 PM UTC");
  await expect(utc.locator(".price")).toHaveText("Est. from $20.00 / ticket");
  await expect(utc.locator(".poster-title")).toContainText("MIDNIGHT");
  await expect(timed.getByRole("button", { name: /save/i })).toHaveCount(0);
  await expect(page.locator(".site-footer")).toContainText("Events and stored prices from the Seat Freak API.");
  await expect(page.getByText("Hollow Pines Live")).toHaveCount(0);
  await expect(page.getByLabel("Featured demo event")).toHaveCount(0);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("api-catalog.png"), fullPage: true });
});

test("search, category, city, dates and sort send supported API parameters", async ({ page }) => {
  const requests = await mockApi(page, () => ({ body: pageOf(catalog.slice(0, 1)) }));
  await page.goto("/");
  await expect(cards(page)).toHaveCount(1);
  await page.getByLabel("Search events or places").fill("hokies");
  await page.getByLabel("City").fill("Blacksburg");
  await page.getByLabel("From").fill("2026-12-01");
  await page.getByLabel("To").fill("2026-12-31");
  await page.getByRole("button", { name: "Find events" }).click();
  await expect(page).toHaveURL(/q=hokies/);
  await expect.poll(() => lastParams(requests).q).toBe("hokies");
  expect(lastParams(requests)).toMatchObject({
    city: "Blacksburg",
    start: "2026-12-01T05:00:00.000Z",
    end: "2027-01-01T05:00:00.000Z",
  });

  await page.getByLabel("Category").selectOption("Arts & Theatre");
  await expect.poll(() => lastParams(requests).category).toBe("Arts & Theatre");
  await page.locator("#sort").selectOption("price");
  await expect.poll(() => lastParams(requests).sort).toBe("price");
  expect(lastParams(requests)).toMatchObject({ q: "hokies", city: "Blacksburg", order: "asc", offset: "0" });
});

test("an end date before the start date is rejected before any request", async ({ page }) => {
  const requests = await mockApi(page, () => ({ body: pageOf(catalog) }));
  await page.goto("/");
  await expect(cards(page)).toHaveCount(3);
  const before = eventRequests(requests).length;
  await page.getByLabel("From").fill("2026-12-10");
  await page.getByLabel("To").fill("2026-12-01");
  await expect(page.getByText("End date must be on or after the start date.")).toBeVisible();
  await expect(page.getByLabel("To")).toHaveAttribute("aria-invalid", "true");
  await page.getByRole("button", { name: "Find events" }).click();
  await page.waitForTimeout(300);
  expect(eventRequests(requests)).toHaveLength(before);
});

test("pagination requests the next offset and filter changes reset it", async ({ page }) => {
  const requests = await mockApi(page, (url) => {
    const offset = Number(url.searchParams.get("offset"));
    const items = Array.from({ length: offset >= 24 ? 6 : 12 }, (_, i) => summary({ id: offset + i + 1, name: `Event ${offset + i + 1}` }));
    return { body: pageOf(items, { total: 30, offset }) };
  });
  await page.goto("/");
  await expect(page.getByRole("status").first()).toHaveText("1–12 of 30 events");
  const pager = page.getByRole("navigation", { name: "Event pages" });
  await expect(pager.getByRole("button", { name: "Previous" })).toBeDisabled();
  await pager.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("status").first()).toHaveText("13–24 of 30 events");
  expect(lastParams(requests).offset).toBe("12");
  await pager.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("status").first()).toHaveText("25–30 of 30 events");
  await expect(pager.getByRole("button", { name: "Next" })).toBeDisabled();
  await expect(pager).toContainText("Page 3 of 3");

  await page.locator("#sort").selectOption("price");
  await expect(page.getByRole("status").first()).toHaveText("1–12 of 30 events");
  expect(lastParams(requests)).toMatchObject({ sort: "price", offset: "0" });
});

test("empty results offer to clear filters", async ({ page }) => {
  const requests = await mockApi(page, (url) => ({ body: pageOf(url.searchParams.get("q") ? [] : catalog) }));
  await page.goto("/?q=zzz");
  await expect(page.getByText("No events match that search.")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(cards(page)).toHaveCount(3);
  expect(lastParams(requests).q).toBeUndefined();
});

test("server errors show the problem and retry without falling back to fixtures", async ({ page }) => {
  let fail = true;
  await mockApi(page, () => (fail ? { status: 500, body: { detail: "Traceback: secret internals" } } : { body: pageOf(catalog) }));
  await page.goto("/");
  await expect(page.getByText("We couldn’t load events.")).toBeVisible();
  await expect(page.getByText("The API had a problem. Try again in a moment.")).toBeVisible();
  await expect(page.getByText("secret internals")).toHaveCount(0);
  await expect(cards(page)).toHaveCount(0);
  fail = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(cards(page)).toHaveCount(3);
});

test("network failures and validation errors are explained, not hidden", async ({ page }) => {
  let reply = "abort";
  await mockApi(page, () => reply);
  await page.goto("/");
  await expect(page.getByText("Couldn’t reach the Seat Freak API. Check that it’s running and try again.")).toBeVisible();
  await expect(page.getByText("Hollow Pines Live")).toHaveCount(0);

  reply = { status: 422, body: { detail: [{ loc: ["query", "start"], msg: "Input should be a valid datetime", input: "private-input" }] } };
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("Some of those details aren’t valid. Input should be a valid datetime.")).toBeVisible();
  await expect(page.getByText("private-input")).toHaveCount(0);
});

test("a slow earlier response never replaces newer results", async ({ page }) => {
  await mockApi(page, (url) =>
    url.searchParams.get("q")
      ? { body: pageOf([summary({ id: 9, name: "Newest search result" })]) }
      : { body: pageOf([summary({ id: 8, name: "Stale first result" })]), delay: 1500 },
  );
  await page.goto("/");
  await page.getByLabel("Search events or places").fill("newest");
  await page.getByRole("button", { name: "Find events" }).click();
  await expect(cards(page)).toHaveText([/Newest search result/]);
  await page.waitForTimeout(1800);
  await expect(page.getByText("Stale first result")).toHaveCount(0);
  await expect(cards(page)).toHaveCount(1);
});

test("unsafe API ids are rejected instead of rounded", async ({ page }) => {
  await mockApi(page, () => ({ body: pageOf([summary({ id: 2 ** 53 + 2 })]) }));
  await page.goto("/");
  await expect(page.getByText("The API returned an id this app can’t use safely.")).toBeVisible();
});

test("event details show provider offers, availability and history; booking stays unavailable", async ({ page }, testInfo) => {
  const requests = await mockApi(page, (url) =>
    url.pathname === "/api/events/7" ? { body: detail() } : { body: pageOf([summary({ id: 7 })]) },
  );
  await page.goto("/");
  await page.getByRole("link", { name: "Hokies vs. Cavaliers", exact: true }).click();
  await expect(page).toHaveURL(/\/events\/7$/);
  await expect(page.getByRole("heading", { level: 1, name: "Hokies vs. Cavaliers" })).toBeVisible();
  await expect(page.locator(".event-facts")).toContainText("Sat, Nov 28, 2026 · Time TBA");
  await expect(page.locator(".event-facts")).toContainText("185 Beamer Way, Blacksburg, VA");
  await expect(page.getByText("No description yet.")).toBeVisible();
  await expect(page.getByText("With Virginia Tech Hokies.")).toBeVisible();

  const offers = page.getByRole("list", { name: "Provider offers" }).getByRole("listitem");
  await expect(offers).toHaveCount(3);
  const [seatgeek, ticketmaster, seed] = [0, 1, 2].map((i) => offers.nth(i));
  await expect(seatgeek).toContainText("Not selling");
  await expect(seatgeek).toContainText("Sold out");
  await expect(seatgeek).not.toContainText("Lowest available");
  await expect(seatgeek.getByRole("link")).toHaveCount(0);
  await expect(ticketmaster).toContainText("Lowest available");
  await expect(ticketmaster).toContainText("$45.50");
  await expect(ticketmaster.getByRole("link", { name: /View on Ticketmaster/ })).toHaveAttribute("target", "_blank");
  await expect(seed).toContainText("Seed estimate");
  await expect(seed).toContainText("Est. $52.00");

  await page.getByText("Price history (2)").click();
  await expect(page.locator(".price-history tbody tr")).toHaveCount(2);
  await expect(page.locator(".price-history tbody tr").first()).toContainText("Ticketmaster");

  await expect(page.getByRole("button", { name: "Booking coming soon" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Sign in to save" })).toHaveAttribute("href", "/login?next=%2Fevents%2F7");
  await expect(page.getByText("Continue to demo checkout")).toHaveCount(0);
  expect(requests.map((u) => u.pathname)).toContain("/api/events/7");
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("api-event.png"), fullPage: true });
});

test("detail without a timezone is shown in UTC and says so; no offers is not 'sold out'", async ({ page }) => {
  await mockApi(page, () => ({
    body: detail({ time_tba: false, timezone: null, starts_at: "2026-12-10T23:30:00Z", sources: [], price_history: [], performers: [], description: "Bring a coat." }),
  }));
  await page.goto("/events/7");
  await expect(page.locator(".event-facts")).toContainText("Thu, Dec 10, 2026 · 11:30 PM UTC");
  await expect(page.getByText("This event has no timezone, so the time is shown in UTC.")).toBeVisible();
  await expect(page.getByText("No source has listed this event with a price yet.")).toBeVisible();
  await expect(page.getByText("Bring a coat.")).toBeVisible();
  await expect(page.getByText(/Price history/)).toHaveCount(0);
});

test("an available source without a price is never marked lowest", async ({ page }) => {
  await mockApi(page, () => ({
    body: detail({
      sources: [{ source: "ticketmaster", external_id: "tm-1", url: null, sale_status: "onsale", available: true, fetched_at: "2026-11-21T12:00:00Z", current_price: null }],
      price_history: [],
    }),
  }));
  await page.goto("/events/7");
  const offer = page.getByRole("list", { name: "Provider offers" }).getByRole("listitem");
  await expect(offer).toContainText("No price");
  await expect(offer).not.toContainText("Lowest available");
});

test("unknown and malformed event ids show not found; malformed ids never reach the API", async ({ page }) => {
  const requests = await mockApi(page, () => ({ status: 404, body: { detail: "Event not found" } }));
  await page.goto("/events/404");
  await expect(page.getByText("This page isn’t on the lineup.")).toBeVisible();
  for (const id of ["hollow-pines", "0", "-3", "1.5", "99999999999999999999"]) {
    await page.goto(`/events/${id}`);
    await expect(page.getByText("This page isn’t on the lineup.")).toBeVisible();
  }
  expect([...new Set(requests.map((u) => u.pathname))]).toEqual(["/api/events/404"]);
});

test("event detail errors can be retried", async ({ page }) => {
  let fail = true;
  await mockApi(page, () => (fail ? "abort" : { body: detail() }));
  await page.goto("/events/7");
  await expect(page.getByText("We couldn’t load this event.")).toBeVisible();
  fail = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Hokies vs. Cavaliers" })).toBeVisible();
});

test("saved items and checkout are clearly unavailable in API mode", async ({ page }) => {
  await mockApi(page, () => ({ body: pageOf(catalog) }));
  for (const [path, title] of [
    ["/saved", "Saved events need an account."],
    ["/checkout/7?listing=12", "Booking isn’t available yet."],
    ["/confirmation", "Booking isn’t available yet."],
  ]) {
    await page.goto(path);
    await expect(page.getByText(title)).toBeVisible();
  }
  await expect(page.locator(".saved-count")).toHaveCount(0);
});

test("an invalid data mode is reported instead of silently using demo data", async ({ page }) => {
  await page.goto("http://127.0.0.1:4177/");
  await expect(page.getByText("Seat Freak isn’t configured correctly.")).toBeVisible();
  await expect(page.getByText(/VITE_DATA_MODE must be "demo" or "api", not "live"/)).toBeVisible();
  await expect(page.getByText("Hollow Pines Live")).toHaveCount(0);
});
