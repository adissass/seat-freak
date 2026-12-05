import { test, expect } from "@playwright/test";

const starts = new Date(Date.now() + 3 * 86400000).toISOString();
const recorded = new Date().toISOString();
const price = {
  listing_id: 21,
  source: "seed",
  min_price: 12.5,
  max_price: null,
  currency: "USD",
  url: null,
  fetched_at: recorded,
};
const event = {
  id: 1,
  name: "Database Concert",
  starts_at: starts,
  timezone: "America/New_York",
  time_tba: false,
  status: "scheduled",
  category: "Rock",
  parent_category: "Music",
  venue_name: "Database Hall",
  city: "Blacksburg",
  state: "VA",
  image_url: null,
  cheapest_price: 12.5,
  currency: "USD",
  cheapest_source: "seed",
};
const movie = {
  id: 2,
  title: "Database Movie",
  release_date: "2026-11-01",
  poster_url: null,
  genres: [{ id: 1, name: "Drama" }],
  vote_average: 7.5,
};
const show = {
  showtime_id: 3,
  booking_event_id: null,
  movie_id: 2,
  movie_title: movie.title,
  starts_at: starts,
  timezone: "America/New_York",
  format: "standard",
  theater: { id: 4, name: "Database Cinema", city: "Blacksburg", state: "VA" },
  distance_miles: null,
  price,
  booking_url: null,
};
const user = { id: 1, display_name: "Demo User", email: "demo@example.com" };

async function setup(page) {
  const state = {
    saved: [],
    nextSavedId: 5,
    orders: [],
    alerts: [],
    nextAlertId: 8,
    alertPrice: price,
    orderPosts: 0,
    requests: [],
    conflict: false,
    failOrder: false,
    dropOrderResponse: false,
    orderKeys: [],
    idempotency: new Map(),
    user,
  };
  await page.route("http://127.0.0.1:8000/api/**", async (route) => {
    const request = route.request(),
      url = new URL(request.url()),
      path = url.pathname.slice(4),
      method = request.method();
    state.requests.push({
      path,
      method,
      query: url.search,
      authorization: request.headers().authorization,
    });
    const reply = (json, status = 200) => route.fulfill({ status, json });
    if (path === "/auth/login")
      return reply({ access_token: "test-access-token", token_type: "bearer" });
    if (path === "/auth/register") return reply(user, 201);
    if (path === "/auth/me") return reply(state.user);
    if (path === "/events")
      return reply({
        items: [event],
        total: state.eventTotal ?? 1,
        offset: Number(url.searchParams.get("offset") ?? 0),
        limit: 20,
      });
    if (path === "/events/1")
      return reply({
        ...event,
        description: "An event loaded through the API.",
        venue: { name: event.venue_name, city: event.city },
        sources: [
          {
            source: "seed",
            sale_status: "unknown",
            available: true,
            current_price: price,
          },
        ],
        price_history: [
          {
            source: "seed",
            min_price: 12.5,
            currency: "USD",
            fetched_at: recorded,
          },
        ],
      });
    if (path === "/cheapest/events/1")
      return reply({
        event_id: 1,
        event_name: event.name,
        cheapest: price,
        by_source: [price],
      });
    if (path === "/movies")
      return reply({ items: [movie], total: 1, offset: 0, limit: 20 });
    if (path === "/movies/2")
      return reply({
        ...movie,
        overview: "A movie from the database.",
        runtime_minutes: null,
      });
    if (path === "/movies/2/showtimes") return reply([show]);
    if (
      ["/watchlist", "/orders", "/alerts"].some((prefix) =>
        path.startsWith(prefix),
      )
    ) {
      if (request.headers().authorization !== "Bearer test-access-token")
        return reply({ detail: "Not authenticated" }, 401);
    }
    if (path === "/watchlist" && method === "GET") return reply(state.saved);
    if (path === "/watchlist" && method === "POST") {
      const body = request.postDataJSON();
      if (
        state.saved.some((item) =>
          body.event_id
            ? item.event?.id === body.event_id
            : item.movie?.id === body.movie_id,
        )
      )
        return reply({ detail: "Already in your watchlist" }, 409);
      const item = {
        id: state.nextSavedId++,
        item_type: body.movie_id ? "movie" : "event",
        movie: body.movie_id ? movie : null,
        event: body.event_id ? event : null,
      };
      state.saved.push(item);
      return reply(item, 201);
    }
    if (/^\/watchlist\/\d+$/.test(path) && method === "DELETE") {
      const target = Number(path.split("/").pop());
      if (!state.saved.some((item) => item.id === target))
        return reply({ detail: "Not found" }, 404);
      state.saved = state.saved.filter((item) => item.id !== target);
      return route.fulfill({ status: 204 });
    }
    if (path === "/orders" && method === "GET") return reply(state.orders);
    if (path === "/orders" && method === "POST") {
      state.orderPosts++;
      const key = request.headers()["idempotency-key"];
      const body = request.postDataJSON();
      state.orderKeys.push(key);
      expect(key).toBeTruthy();
      expect(new URL(page.url()).searchParams.get("order_key")).toBe(key);
      const previous = state.idempotency.get(key);
      if (previous) {
        if (
          previous.listing_id !== body.listing_id ||
          previous.quantity !== body.quantity
        )
          return reply(
            { detail: "Idempotency key reused with different order details" },
            409,
          );
        return reply(previous, 200);
      }
      if (state.conflict)
        return reply({ detail: "Listing price changed" }, 409);
      if (state.failOrder) return route.abort();
      const order = {
        id: 7 + state.orders.length,
        listing_id: body.listing_id,
        item_type: "showtime",
        item_name: movie.title,
        starts_at: starts,
        timezone: "America/New_York",
        time_tba: false,
        source: "seed",
        quantity: body.quantity,
        unit_price: 12.5,
        total_price: 12.5 * body.quantity,
        currency: "USD",
        status: "confirmed",
        created_at: recorded,
      };
      state.orders.push(order);
      state.idempotency.set(key, order);
      if (state.dropOrderResponse) {
        state.dropOrderResponse = false;
        return route.abort();
      }
      return reply(order, 201);
    }
    if (path === "/orders/7/cancel") {
      state.orders[0].status = "cancelled";
      return reply(state.orders[0]);
    }
    if (path === "/alerts" && method === "GET") return reply(state.alerts);
    if (path === "/alerts" && method === "POST") {
      const body = request.postDataJSON();
      if (
        state.alerts.some((a) =>
          body.event_id
            ? a.event_id === body.event_id
            : a.movie_id === body.movie_id,
        )
      )
        return reply(
          { detail: "You already have an alert for this item" },
          409,
        );
      const matched =
        state.alertPrice && body.target_price >= state.alertPrice.min_price;
      const alert = {
        id: state.nextAlertId++,
        event_id: body.event_id ?? null,
        movie_id: body.movie_id ?? null,
        item_name: body.movie_id ? movie.title : event.name,
        target_price: body.target_price,
        currency: body.currency,
        is_active: true,
        triggered_at: matched ? recorded : null,
        triggered_price: matched ? state.alertPrice : null,
      };
      state.alerts.push(alert);
      return reply(alert, 201);
    }
    if (/^\/alerts\/\d+$/.test(path) && method === "DELETE") {
      state.alerts = state.alerts.filter(
        (a) => a.id !== Number(path.split("/").pop()),
      );
      return route.fulfill({ status: 204 });
    }
    if (/^\/alerts\/\d+\/(pause|resume|reset)$/.test(path)) {
      const alert = state.alerts.find(
        (a) => a.id === Number(path.split("/")[2]),
      );
      if (!alert) return reply({ detail: "Not found" }, 404);
      alert.is_active = !path.endsWith("pause");
      if (path.endsWith("reset")) {
        alert.triggered_at = null;
        alert.triggered_price = null;
      }
      if (
        alert.is_active &&
        !alert.triggered_at &&
        state.alertPrice &&
        alert.target_price >= state.alertPrice.min_price
      ) {
        alert.triggered_at = new Date().toISOString();
        alert.triggered_price = state.alertPrice;
      }
      return reply(alert);
    }
    return reply({ detail: "Not found" }, 404);
  });
  return state;
}
async function login(page, returnTo = "/movies/2") {
  await page.goto(`/login?returnTo=${encodeURIComponent(returnTo)}`);
  await page.getByLabel("Email", { exact: true }).fill("demo@example.com");
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

test("navbar sign-in preserves the current destination through registration and login", async ({
  page,
}) => {
  const state = await setup(page);
  await page.goto("/events/1?from=search");
  await page
    .getByRole("banner")
    .getByRole("link", { name: "Sign in", exact: true })
    .click();
  await expect(page).toHaveURL(/returnTo=%2Fevents%2F1%3Ffrom%3Dsearch$/);
  await page.getByRole("link", { name: "New here? Create an account" }).click();
  await page.getByLabel("Your name").fill("New user");
  await page.getByLabel("Email", { exact: true }).fill("new@example.com");
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Your account is ready." }),
  ).toBeVisible();
  await page
    .getByRole("main")
    .getByRole("link", { name: "Sign in", exact: true })
    .click();
  await page.getByLabel("Email", { exact: true }).fill("new@example.com");
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByLabel("Password", { exact: true }).press("Enter");
  await expect(page).toHaveURL(/\/events\/1\?from=search$/);
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  expect(
    state.requests
      .filter((request) => request.method === "POST")
      .map((request) => request.path),
  ).toEqual(["/auth/register", "/auth/login"]);
});

test("registration validates password bytes and recovers from duplicate and network errors", async ({
  page,
}) => {
  const state = await setup(page);
  await page.goto("/register");
  await page.getByLabel("Your name").fill("New user");
  await page.getByLabel("Email", { exact: true }).fill("new@example.com");
  await page.getByLabel("Password", { exact: true }).fill("é".repeat(37));
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("at most 72 bytes");
  expect(
    state.requests.some((request) => request.path === "/auth/register"),
  ).toBe(false);
  let attempt = 0;
  await page.route("**/api/auth/register", (route) => {
    attempt++;
    if (attempt === 1)
      return route.fulfill({
        status: 409,
        json: { detail: "Email is already registered" },
      });
    if (attempt === 2) return route.abort("failed");
    return route.fulfill({ status: 201, json: user });
  });
  await page.getByLabel("Password", { exact: true }).fill("password123");
  const submit = page.getByRole("button", {
    name: "Create account",
    exact: true,
  });
  await submit.click();
  await expect(page.getByRole("alert")).toContainText(
    "Email is already registered",
  );
  await submit.click();
  await expect(page.getByRole("alert")).toContainText(
    "Couldn’t reach Seat Freak",
  );
  await submit.click();
  await expect(
    page.getByRole("heading", { name: "Your account is ready." }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
});

test("logout clears verified account data on reload and another account cannot see old saves", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await page.goto("/saved");
  await expect(
    page.getByRole("heading", { name: movie.title, exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: movie.title, exact: true }),
  ).toHaveCount(0);
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  state.user = { ...user, id: 2, display_name: "Another user" };
  state.saved = [];
  await login(page, "/saved");
  await expect(page.getByRole("banner")).toContainText("Another user");
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: movie.title, exact: true }),
  ).toHaveCount(0);
});

test("API catalog uses server filters and movie showtimes, never fixture events", async ({
  page,
}, info) => {
  const state = await setup(page);
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Hollow Pines Live", { exact: true }),
  ).toHaveCount(0);
  await page.getByLabel("Search events", { exact: true }).fill("Database");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect
    .poll(() =>
      state.requests.some(
        (r) => r.path === "/events" && r.query.includes("q=Database"),
      ),
    )
    .toBeTruthy();
  await page.getByRole("link", { name: "Movies", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: movie.title, exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Find showtimes", exact: true }).click();
  await expect(
    page.getByText("Runtime unavailable", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: show.theater.name }),
  ).toBeVisible();
  await page.getByLabel("ZIP code").fill("24060");
  await page.getByRole("button", { name: "Find showtimes" }).click();
  await expect
    .poll(() =>
      state.requests.some(
        (r) => r.path.endsWith("/showtimes") && r.query.includes("zip=24060"),
      ),
    )
    .toBeTruthy();
  await page.screenshot({
    path: info.outputPath("movie-detail.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
});

test("malformed movie URL filters block showtime requests and can be cleared", async ({
  page,
}, info) => {
  const state = await setup(page);
  for (const search of [
    "zip=abc",
    "day=2027-02-29",
    "day=not-a-date",
    "radius_miles=999",
    "radius_miles=0.5",
    "zip=24060&zip=24061",
    "lat=37",
  ]) {
    state.requests = [];
    await page.goto(`/movies/2?${search}`);
    await expect(page.getByRole("alert")).toContainText(
      "Clear showtime filters",
    );
    expect(
      state.requests.filter((r) => r.path.endsWith("/showtimes")),
    ).toHaveLength(0);
    await expect(page.locator(".showtime-row")).toHaveCount(0);
  }
  await page.screenshot({
    path: info.outputPath("movie-invalid-url.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Clear showtime filters", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: show.theater.name }),
  ).toBeVisible();
  await expect(page.getByLabel("Radius (miles)")).toHaveValue("25");
  await expect(page).toHaveURL("/movies/2");
});

test("valid movie filter URLs normalize, restore controls and send matching requests", async ({
  page,
}, info) => {
  const state = await setup(page);
  const day = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  await page.goto(`/movies/2?zip=+24060-1234+&day=${day}&radius_miles=01.50`);
  await expect(page).toHaveURL(
    `/movies/2?zip=24060-1234&day=${day}&radius_miles=1.5`,
  );
  await expect(page.getByLabel("ZIP code")).toHaveValue("24060-1234");
  await expect(page.getByLabel("Day", { exact: true })).toHaveValue(day);
  await expect(page.getByLabel("Radius (miles)")).toHaveValue("1.5");
  await expect
    .poll(
      () => state.requests.filter((r) => r.path.endsWith("/showtimes")).length,
    )
    .toBe(1);
  const query = new URLSearchParams(
    state.requests.find((r) => r.path.endsWith("/showtimes")).query,
  );
  expect(Object.fromEntries(query)).toEqual({
    zip: "24060-1234",
    day,
    radius_miles: "1.5",
    limit: "200",
  });
  await page.reload();
  await expect(page.getByLabel("Day", { exact: true })).toHaveValue(day);
  await expect(
    page.getByRole("heading", { name: show.theater.name }),
  ).toBeVisible();
  await page.getByLabel("Radius (miles)").fill("200");
  await page
    .getByRole("button", { name: "Find showtimes", exact: true })
    .click();
  await expect(page).toHaveURL(new RegExp("radius_miles=200$"));
  // Wait for React to commit the submitted filter before reversing navigation.
  await expect
    .poll(() =>
      state.requests.some(
        (r) =>
          r.path.endsWith("/showtimes") &&
          new URLSearchParams(r.query).get("radius_miles") === "200",
      ),
    )
    .toBe(true);
  await page.goBack();
  await expect(page.getByLabel("Radius (miles)")).toHaveValue("1.5");
  await page.goForward();
  await expect(page.getByLabel("Radius (miles)")).toHaveValue("200");
  await expect(
    page.getByRole("heading", { name: show.theater.name }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("movie-filtered-showtimes.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("unknown movie locations, server date limits, empty results and network retry stay explicit", async ({
  page,
}, info) => {
  await setup(page);
  let fail = true;
  await page.route("**/api/movies/2/showtimes?**", (route) => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get("zip") === "00000")
      return route.fulfill({
        status: 422,
        json: { detail: "No known theaters or venues near zip 00000" },
      });
    if (params.get("day") === "1900-01-01")
      return route.fulfill({
        status: 422,
        json: { detail: "day must be within a year of today" },
      });
    if (params.get("radius_miles") === "1") return route.fulfill({ json: [] });
    if (fail) return route.abort("failed");
    return route.fallback();
  });
  await page.goto("/movies/2?zip=00000");
  await expect(page.getByRole("alert")).toContainText(
    "No known theaters or venues",
  );
  await expect(page.locator(".showtime-row")).toHaveCount(0);
  await page.screenshot({
    path: info.outputPath("movie-unknown-location.png"),
    fullPage: true,
  });
  await page.goto("/movies/2?day=1900-01-01");
  await expect(page.getByRole("alert")).toContainText("within a year");
  await page.goto("/movies/2?radius_miles=1");
  await expect(
    page.getByRole("heading", { name: "No showtimes found." }),
  ).toBeVisible();
  await page.goto("/movies/2?zip=24060");
  await expect(page.getByRole("alert")).toContainText(
    "Couldn’t reach Seat Freak",
  );
  fail = false;
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: show.theater.name }),
  ).toBeVisible();
});

test("login, movie watchlist, alerts, persisted receipt and cancellation", async ({
  page,
}, info) => {
  const state = await setup(page);
  await login(page);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Alert me at or below (USD)").fill("10");
  await page.getByRole("button", { name: "Set alert" }).click();
  await expect(
    page.getByText("Price alert saved.", { exact: false }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await expect(page.getByRole("link", { name: "Choose offer" })).toHaveCount(0);
  await expect(
    page.getByText("Provider price only · local inventory is separate"),
  ).toBeVisible();
  // Keep legacy selection-order regression coverage, independently of discovery's future booking handoff.
  await page.goto(`/checkout/movies/2?listing=21&day=${starts.slice(0, 10)}`);
  await page.getByLabel("Ticket quantity").selectOption("3");
  await expect(page.locator(".summary-total")).toContainText("$37.50 USD");
  await page.getByRole("button", { name: "Confirm simulated order" }).click();
  await expect(page).toHaveURL(/\/orders\/7$/);
  await page.reload();
  await expect(
    page.getByRole("region", { name: "Simulated order receipt" }),
  ).toContainText("$37.50 USD");
  expect(state.orderPosts).toBe(1);
  await page.screenshot({
    path: info.outputPath("receipt.png"),
    fullPage: true,
  });
  await expect(page.getByRole("link", { name: "Orders", exact: true })).toHaveCount(0);
  await page.getByRole("link", { name: "All orders", exact: true }).click();
  await page.getByRole("button", { name: "Cancel simulated order" }).click();
  await expect(page.getByText(/3 tickets.*cancelled/)).toBeVisible();
  await page.getByRole("link", { name: "Alerts", exact: true }).click();
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Resume", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Delete alert" }).click();
  await expect(page.getByText("No price alerts yet.")).toBeVisible();
  await page.getByRole("link", { name: "Saved", exact: true }).click();
  await page.getByRole("button", { name: "Remove saved item" }).click();
  await expect(page.getByText("Nothing saved. Yet.")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
});

test("API errors are recoverable without silently displaying demo data", async ({
  page,
}) => {
  await setup(page);
  await page.route("**/api/movies?**", (route) =>
    route.fulfill({
      status: 503,
      contentType: "text/html",
      body: "Server unavailable",
    }),
  );
  await page.goto("/movies");
  await expect(page.getByRole("alert")).toContainText(
    "server couldn’t complete",
  );
  await expect(
    page.getByText("Hollow Pines Live", { exact: true }),
  ).toHaveCount(0);
  await page.unroute("**/api/movies?**");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(
    page.getByRole("heading", { name: movie.title, exact: true }),
  ).toBeVisible();
  await page.goto("/movies/not-an-id");
  await expect(page.getByRole("alert").first()).toContainText(
    "invalid or unsupported ID",
  );
});

test("expired credentials clear private state and preserve checkout destination", async ({
  page,
}) => {
  await setup(page);
  await login(page, "/checkout/events/1?listing=21");
  await page.route("**/api/orders", (route) =>
    route.fulfill({ status: 401, json: { detail: "Not authenticated" } }),
  );
  await page.getByRole("button", { name: "Confirm simulated order" }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  const prompt = page
    .getByRole("link", { name: "Sign in", exact: true })
    .last();
  await expect(prompt).toHaveAttribute("href", /returnTo=.*checkout/);
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
});

test("changed offers block retry while network failures allow the same request", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/checkout/events/1?listing=21");
  state.conflict = true;
  await page.getByRole("button", { name: "Confirm simulated order" }).click();
  await expect(page.getByRole("alert")).toContainText("Listing price changed");
  await expect(
    page.getByRole("button", { name: "Retry same order" }),
  ).toBeDisabled();
  expect(state.orderPosts).toBe(1);
  state.conflict = false;
  state.failOrder = true;
  await page.reload();
  await page.getByRole("button", { name: "Retry same order" }).click();
  await expect(page.getByRole("alert")).toContainText("result is uncertain");
  await expect(
    page.getByRole("link", { name: "Check my orders" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Retry same order" }),
  ).toBeEnabled();
  expect(state.orderPosts).toBe(2);
  expect(new Set(state.orderKeys).size).toBe(1);
});

test("a lost success response can be recovered after refresh even if the price changed", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/checkout/events/1?listing=21");
  state.dropOrderResponse = true;
  await page.getByLabel("Ticket quantity").selectOption("3");
  await page.getByRole("button", { name: "Confirm simulated order" }).click();
  await expect(page.getByRole("alert")).toContainText("result is uncertain");
  expect(state.orders).toHaveLength(1);
  const recoverUrl = page.url();
  await page.route("**/api/cheapest/events/1", (route) =>
    route.fulfill({ json: { by_source: [] } }),
  );
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Recover your previous submission." }),
  ).toBeVisible();
  expect(state.orderPosts).toBe(1);
  await page.getByRole("button", { name: "Retry same order" }).click();
  await expect(page).toHaveURL(/\/orders\/7$/);
  await expect(
    page.getByRole("region", { name: "Simulated order receipt" }),
  ).toContainText("$37.50 USD");
  expect(state.orderPosts).toBe(2);
  expect(state.orders).toHaveLength(1);
  expect(new Set(state.orderKeys).size).toBe(1);
  state.orders[0].status = "cancelled";
  await page.goto(recoverUrl);
  await page.getByRole("button", { name: "Retry same order" }).click();
  await expect(page.getByText("Order #7 · cancelled")).toBeVisible();
  expect(state.orders).toHaveLength(1);
});

test("rapid double confirmation sends one purchase and a new intent gets a new key", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/checkout/events/1?listing=21");
  await page
    .getByRole("button", { name: "Confirm simulated order" })
    .evaluate((button) => {
      button.click();
      button.click();
    });
  await expect(page).toHaveURL(/\/orders\/7$/);
  expect(state.orderPosts).toBe(1);
  await page.goto("/checkout/events/1?listing=21");
  await page.getByRole("button", { name: "Confirm simulated order" }).click();
  await expect(page).toHaveURL(/\/orders\/8$/);
  expect(state.orders).toHaveLength(2);
  expect(new Set(state.orderKeys).size).toBe(2);
});

test("unavailable offers and unknown prices remain unavailable", async ({
  page,
}) => {
  await setup(page);
  await page.route("**/api/movies/2/showtimes?**", (route) =>
    route.fulfill({ json: [{ ...show, price: null }] }),
  );
  await page.goto("/movies/2");
  await expect(
    page.getByText("Price unavailable", { exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Choose offer" })).toHaveCount(0);
  await page.route("**/api/events/1", (route) =>
    route.fulfill({
      json: {
        ...event,
        venue: { name: "Hall", city: "Blacksburg" },
        description: null,
        sources: [{ source: "seed", sale_status: "soldout", available: false }],
        price_history: [],
      },
    }),
  );
  await page.goto("/events/1");
  await expect(
    page.getByText("No seller prices available.", { exact: false }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Choose offer" })).toHaveCount(0);
});

test("registration requires an explicit login and rejects external return URLs", async ({
  page,
}) => {
  await setup(page);
  await page.goto("/register?returnTo=https://example.com");
  await page.getByLabel("Your name").fill("New user");
  await page.getByLabel("Email", { exact: true }).fill("new@example.com");
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.getByText("Your account is ready.")).toBeVisible();
  const contrast = await page
    .getByRole("main")
    .getByRole("link", { name: "Sign in", exact: true })
    .evaluate((link) => {
      const luminance = (color) => {
        const [r, g, b] = color
          .match(/[\d.]+/g)
          .slice(0, 3)
          .map((value) => {
            const channel = Number(value) / 255;
            return channel <= 0.04045
              ? channel / 12.92
              : ((channel + 0.055) / 1.055) ** 2.4;
          });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const style = getComputedStyle(link);
      const values = [luminance(style.color), luminance(style.backgroundColor)];
      return (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
    });
  expect(contrast).toBeGreaterThanOrEqual(4.5);
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  await page.getByRole("link", { name: "Sign in", exact: true }).last().click();
  await expect(page.getByLabel("Email", { exact: true })).toBeVisible();
  await expect(page).toHaveURL(/\/login\?returnTo=%2F$/);
});

test("event date filters use local day bounds and reject reversed ranges", async ({
  page,
}) => {
  const state = await setup(page);
  await page.goto("/");
  await page.getByLabel("From date", { exact: true }).fill("2026-03-08");
  await page.getByLabel("To date", { exact: true }).fill("2026-03-08");
  await expect
    .poll(() =>
      state.requests.some((r) => {
        const q = new URLSearchParams(r.query);
        return (
          q.get("start") === "2026-03-08T05:00:00.000Z" &&
          q.get("end") === "2026-03-09T03:59:59.999Z"
        );
      }),
    )
    .toBeTruthy();
  const count = state.requests.length;
  await page.getByLabel("From date", { exact: true }).fill("2026-03-09");
  await expect(page.getByRole("alert")).toContainText("on or after");
  expect(state.requests.length).toBe(count);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByLabel("From date", { exact: true })).toHaveValue("");
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toBeVisible();
});

test("a delayed search cannot replace a newer result", async ({ page }) => {
  await setup(page);
  let release;
  const paused = new Promise((resolve) => {
    release = resolve;
  });
  let finish;
  const finished = new Promise((resolve) => {
    finish = resolve;
  });
  let slowStarted = false;
  await page.route("**/api/events?**", async (route) => {
    const slow =
      new URL(route.request().url()).searchParams.get("q") === "Slow";
    if (slow) {
      slowStarted = true;
      await paused;
    }
    try {
      await route.fulfill({
        json: {
          items: [
            { ...event, name: slow ? "Old response" : "Latest response" },
          ],
          total: 1,
          offset: 0,
          limit: 20,
        },
      });
    } finally {
      if (slow) finish();
    }
  });
  await page.goto("/");
  await page.getByLabel("Search events", { exact: true }).fill("Slow");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect.poll(() => slowStarted).toBeTruthy();
  await page.getByLabel("Search events", { exact: true }).fill("Fast");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Latest response" }),
  ).toBeVisible();
  release();
  await finished;
  await expect(
    page.getByRole("heading", { name: "Latest response" }),
  ).toBeVisible();
  await expect(page.getByText("Old response")).toHaveCount(0);
});

test("unknown provider metadata and unpriced sellers do not break discovery or promise tickets", async ({
  page,
}) => {
  await setup(page);
  await page.route("**/api/events?**", (route) =>
    route.fulfill({
      json: {
        items: [{ ...event, timezone: "Unknown/Place", currency: "???" }],
        total: 1,
        offset: 0,
        limit: 20,
      },
    }),
  );
  await page.goto("/");
  await expect(page.locator(".event-card")).toContainText("ET");
  await expect(page.locator(".event-card")).toContainText("Price unavailable");
  await page.route("**/api/events/1", (route) =>
    route.fulfill({
      json: {
        ...event,
        description: null,
        venue: { name: "Hall", city: "Blacksburg" },
        price_history: [],
        sources: [
          {
            source: "unpriced",
            external_id: "unknown",
            available: true,
            current_price: null,
          },
          {
            source: "soldout",
            external_id: "stopped",
            available: false,
            current_price: null,
          },
        ],
      },
    }),
  );
  await page.goto("/events/1");
  await expect(
    page.getByRole("list", { name: "Provider status" }),
  ).toContainText("unpriced · Price unavailable");
  await expect(
    page.getByRole("list", { name: "Provider status" }),
  ).toContainText("soldout · Not selling");
  await expect(page.getByRole("link", { name: "Choose offer" })).toHaveCount(0);
});

test("blocked storage permits memory-only login and reload signs out", async ({
  page,
}) => {
  await page.addInitScript(() =>
    Object.defineProperty(window, "sessionStorage", {
      get() {
        throw new DOMException("Storage blocked");
      },
    }),
  );
  await setup(page);
  await login(page, "/saved");
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Browser storage is unavailable" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);
});

test("unverified sessions hide account data and can retry restoration", async ({
  page,
}) => {
  await page.addInitScript(() =>
    sessionStorage.setItem("seatfreak.accessToken", "test-access-token"),
  );
  await setup(page);
  let unavailable = true;
  await page.route("**/api/auth/me", (route) =>
    unavailable ? route.abort("failed") : route.fulfill({ json: user }),
  );
  await page.goto("/saved");
  await expect(
    page.getByRole("button", { name: "Retry account connection" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);
  unavailable = false;
  await page.getByRole("button", { name: "Retry account connection" }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
});

test("JWT expiry clears protected state and explains sign-in recovery", async ({
  page,
}) => {
  const now = Date.now();
  await page.clock.install({ time: now });
  const token = `header.${Buffer.from(JSON.stringify({ exp: Math.floor(now / 1000) + 60 })).toString("base64url")}.signature`;
  await page.addInitScript(
    (token) => sessionStorage.setItem("seatfreak.accessToken", token),
    token,
  );
  await setup(page);
  await page.route("**/api/watchlist", (route) => route.fulfill({ json: [] }));
  await page.goto("/saved");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.clock.fastForward(61000);
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  await expect(
    page.getByRole("status").filter({ hasText: "Your session expired" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Retry account connection" }),
  ).toHaveCount(0);
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
});

test("invalid credentials can be submitted by keyboard without storing a token", async ({
  page,
}) => {
  await setup(page);
  await page.route("**/api/auth/login", (route) =>
    route.fulfill({
      status: 401,
      json: { detail: "Invalid email or password" },
    }),
  );
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill("demo@example.com");
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  await page.getByLabel("Password", { exact: true }).press("Enter");
  await expect(page.getByRole("alert")).toContainText(
    "Invalid email or password",
  );
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
});

test("event bookmarks return through sign-in, persist on reload and preserve overlapping movie IDs", async ({
  page,
}, info) => {
  const state = await setup(page);
  state.saved = [
    {
      id: 6,
      item_type: "movie",
      event: null,
      movie: { ...movie, id: event.id },
    },
  ];
  state.nextSavedId = 7;
  await page.goto("/events/1");
  await page
    .getByRole("link", { name: "Sign in to save", exact: true })
    .click();
  await expect(page).toHaveURL(/returnTo=%2Fevents%2F1/);
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL("/events/1");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Saved", exact: true }).click();
  await expect(page.locator(".event-card")).toHaveCount(2);
  await page.screenshot({
    path: info.outputPath("saved-event-mixed-list.png"),
    fullPage: true,
  });
  await page
    .locator(".events-grid > div")
    .filter({ hasText: event.name })
    .getByRole("button", { name: "Remove saved item", exact: true })
    .click();
  await expect(page.locator(".event-card")).toHaveCount(1);
  await expect(page.locator(".event-card")).toContainText(movie.title);
  expect(state.saved.map((item) => item.item_type)).toEqual(["movie"]);
  await page.goto("/events/1");
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Unsave", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toBeVisible();
  expect(state.saved.map((item) => item.item_type)).toEqual(["movie"]);
});

test("event save failures and duplicate conflicts recover from authoritative watchlist state", async ({
  page,
}, info) => {
  const state = await setup(page);
  await login(page, "/events/1");
  let fail = true,
    duplicate = false;
  await page.route("**/api/watchlist", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    if (fail)
      return route.fulfill({ status: 503, json: { detail: "unavailable" } });
    if (duplicate) {
      state.saved = [{ id: 5, item_type: "event", event, movie: null }];
      return route.fulfill({
        status: 409,
        json: { detail: "Already in your watchlist" },
      });
    }
    return route.fallback();
  });
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("server couldn’t");
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toBeEnabled();
  expect(state.saved).toHaveLength(0);
  fail = false;
  duplicate = true;
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Already in your watchlist",
  );
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeEnabled();
  let removeFails = true;
  await page.route("**/api/watchlist/5", (route) =>
    removeFails
      ? route.fulfill({ status: 503, json: { detail: "unavailable" } })
      : route.fallback(),
  );
  await page.getByRole("button", { name: "Unsave", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("server couldn’t");
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeEnabled();
  await page.locator(".event-page-heading").screenshot({
    path: info.outputPath("saved-event-failed-unsave.png"),
  });
  removeFails = false;
  await page.getByRole("button", { name: "Unsave", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toBeEnabled();
  expect(state.saved).toHaveLength(0);
});

test("saved-event list refreshes a concurrently deleted bookmark and retries failed removal", async ({
  page,
}) => {
  const state = await setup(page);
  state.saved = [{ id: 5, item_type: "event", event, movie: null }];
  await login(page, "/saved");
  await expect(page.locator(".event-card")).toHaveCount(1);
  let fail = true;
  await page.route("**/api/watchlist/5", (route) =>
    fail
      ? route.fulfill({ status: 503, json: { detail: "unavailable" } })
      : route.fallback(),
  );
  await page
    .getByRole("button", { name: "Remove saved item", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("server couldn’t");
  await expect(page.locator(".event-card")).toHaveCount(1);
  fail = false;
  state.saved = [];
  await page
    .getByRole("button", { name: "Remove saved item", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("Not found");
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await expect(page.locator(".event-card")).toHaveCount(0);
});

test("unavailable event targets do not save and a removed target recovers to the empty list", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/events/1");
  await page.route("**/api/watchlist", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({ status: 404, json: { detail: "Event not found" } })
      : route.fallback(),
  );
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Event not found");
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toBeEnabled();
  expect(state.saved).toHaveLength(0);
  state.saved = [{ id: 5, item_type: "event", event, movie: null }];
  await page.goto("/saved");
  await expect(page.locator(".event-card")).toHaveCount(1);
  state.saved = [];
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await page.route("**/api/events/1", (route) =>
    route.fulfill({ status: 404, json: { detail: "Event not found" } }),
  );
  await page.goto("/events/1");
  await expect(page.getByRole("alert").first()).toContainText(
    "Event not found",
  );
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toHaveCount(0);
});

test("expired event-save sessions clear private state and another account starts empty", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/events/1");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeVisible();
  await page.route("**/api/watchlist/5", (route) =>
    route.fulfill({ status: 401, json: { detail: "Not authenticated" } }),
  );
  await page.getByRole("button", { name: "Unsave", exact: true }).click();
  await expect(
    page.getByRole("link", { name: "Sign in to save", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  await page.goto("/saved");
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  state.user = { ...user, id: 2, display_name: "Another event fan" };
  state.saved = [];
  await login(page, "/saved");
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toHaveCount(0);
});

test("an in-flight event save cannot repopulate the watchlist after logout", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/events/1");
  let release, started;
  const pending = new Promise((resolve) => (release = resolve)),
    entered = new Promise((resolve) => (started = resolve));
  await page.route("**/api/watchlist", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    started();
    await pending;
    return route.fulfill({
      status: 201,
      json: { id: 5, item_type: "event", event, movie: null },
    });
  });
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await entered;
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  release();
  await expect(
    page.getByRole("link", { name: "Sign in to save", exact: true }),
  ).toBeVisible();
  state.user = { ...user, id: 2, display_name: "New event fan" };
  state.saved = [];
  await login(page, "/saved");
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toHaveCount(0);
});

test("movie catalog saves return through sign-in and stay synchronized with details and mixed saved items", async ({
  page,
}, info) => {
  const state = await setup(page);
  state.saved = [
    {
      id: 6,
      item_type: "event",
      event: { ...event, id: movie.id },
      movie: null,
    },
  ];
  state.nextSavedId = 7;
  await page.goto("/movies?q=Database");
  await page
    .getByRole("link", { name: `Sign in to save ${movie.title}`, exact: true })
    .click();
  await expect(page).toHaveURL(/returnTo=%2Fmovies%3Fq%3DDatabase/);
  await page.getByLabel("Email", { exact: true }).fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL("/movies?q=Database");
  await page
    .getByRole("button", { name: `Save ${movie.title}`, exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: `Unsave ${movie.title}`, exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(
    page.getByRole("button", { name: `Unsave ${movie.title}`, exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("movie-catalog-saved.png"),
    fullPage: true,
  });
  await page.getByRole("link", { name: "Find showtimes", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Unsave", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toBeEnabled();
  await page.getByRole("link", { name: "All movies", exact: true }).click();
  await page
    .getByRole("button", { name: `Save ${movie.title}`, exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: `Unsave ${movie.title}`, exact: true }),
  ).toBeEnabled();
  await page.getByRole("link", { name: "Saved", exact: true }).click();
  await expect(page.locator(".event-card")).toHaveCount(2);
  await expect(
    page.getByRole("button", { name: `Unsave ${movie.title}`, exact: true }),
  ).toHaveCount(0);
  await page
    .locator(".events-grid > div")
    .filter({ hasText: movie.title })
    .getByRole("button", { name: "Remove saved item", exact: true })
    .click();
  await expect(page.locator(".event-card")).toHaveCount(1);
  await expect(page.locator(".event-card")).toContainText(event.name);
  expect(state.saved.map((item) => item.item_type)).toEqual(["event"]);
  await page.getByRole("link", { name: "Movies", exact: true }).click();
  await expect(
    page.getByRole("button", { name: `Save ${movie.title}`, exact: true }),
  ).toBeEnabled();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("movie catalog mutation failures and duplicate saves keep server-selected state and allow retry", async ({
  page,
}, info) => {
  const state = await setup(page);
  await login(page, "/movies");
  let failure = true,
    duplicate = false;
  await page.route("**/api/watchlist", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    if (failure)
      return route.fulfill({ status: 503, json: { detail: "unavailable" } });
    if (duplicate) {
      state.saved = [{ id: 5, item_type: "movie", event: null, movie }];
      return route.fulfill({
        status: 409,
        json: { detail: "Already in your watchlist" },
      });
    }
    return route.fallback();
  });
  await page
    .getByRole("button", { name: `Save ${movie.title}`, exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("server couldn’t");
  await expect(
    page.getByRole("button", { name: `Save ${movie.title}`, exact: true }),
  ).toBeEnabled();
  expect(state.saved).toHaveLength(0);
  failure = false;
  duplicate = true;
  await page
    .getByRole("button", { name: `Save ${movie.title}`, exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText(
    "Already in your watchlist",
  );
  await expect(
    page.getByRole("button", { name: `Unsave ${movie.title}`, exact: true }),
  ).toBeEnabled();
  let removeFails = true;
  await page.route("**/api/watchlist/5", (route) =>
    removeFails
      ? route.fulfill({ status: 503, json: { detail: "unavailable" } })
      : route.fallback(),
  );
  await page
    .getByRole("button", { name: `Unsave ${movie.title}`, exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("server couldn’t");
  await expect(
    page.getByRole("button", { name: `Unsave ${movie.title}`, exact: true }),
  ).toBeEnabled();
  await page.screenshot({
    path: info.outputPath("movie-catalog-unsave-error.png"),
    fullPage: true,
  });
  removeFails = false;
  await page
    .getByRole("button", { name: `Unsave ${movie.title}`, exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: `Save ${movie.title}`, exact: true }),
  ).toBeEnabled();
  expect(state.saved).toHaveLength(0);
});

test("unavailable movies and expired catalog sessions do not produce false saves or expose another account", async ({
  page,
}) => {
  const state = await setup(page);
  await page.route("**/api/movies?**", (route) =>
    route.fulfill({
      json: {
        items: [{ ...movie, poster_url: null, release_date: null, genres: [] }],
        total: 1,
        offset: 0,
        limit: 20,
      },
    }),
  );
  await login(page, "/movies");
  await expect(page.getByText("Release date unavailable")).toBeVisible();
  await expect(page.getByText("Genre unavailable")).toBeVisible();
  let expired = false;
  await page.route("**/api/watchlist", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({
          status: expired ? 401 : 404,
          json: { detail: expired ? "Not authenticated" : "Movie not found" },
        })
      : route.fallback(),
  );
  await page
    .getByRole("button", { name: `Save ${movie.title}`, exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("Movie not found");
  await expect(
    page.getByRole("button", { name: `Save ${movie.title}`, exact: true }),
  ).toBeEnabled();
  expect(state.saved).toHaveLength(0);
  expired = true;
  await page
    .getByRole("button", { name: `Save ${movie.title}`, exact: true })
    .click();
  await expect(
    page.getByRole("link", {
      name: `Sign in to save ${movie.title}`,
      exact: true,
    }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  await page.unroute("**/api/watchlist");
  state.user = { ...user, id: 2, display_name: "Another movie fan" };
  state.saved = [];
  await login(page, "/movies");
  await expect(
    page.getByRole("button", { name: `Save ${movie.title}`, exact: true }),
  ).toBeEnabled();
  await page.getByRole("link", { name: "Saved", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  await page.route("**/api/movies/2", (route) =>
    route.fulfill({ status: 404, json: { detail: "Movie not found" } }),
  );
  await page.goto("/movies/2");
  await expect(page.getByRole("alert")).toContainText("Movie not found");
  await expect(
    page.getByRole("button", { name: "Save", exact: true }),
  ).toHaveCount(0);
});

test("event URLs restore filters and return from details with the same search", async ({
  page,
}) => {
  const state = await setup(page);
  await page.goto("/?city=Blacksburg&from=2026-03-08&sort=bogus&unexpected=1");
  await expect(page).toHaveURL(/\?city=Blacksburg&from=2026-03-08$/);
  await expect(page.getByLabel("Sort by")).toHaveValue("date");
  await expect(page.getByLabel("From date")).toHaveValue("2026-03-08");
  await page.getByLabel("City", { exact: true }).fill("Roanoke");
  await expect(page).toHaveURL(/city=Blacksburg/);
  expect(state.requests.some((r) => r.query.includes("Roanoke"))).toBe(false);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page).toHaveURL(/city=Roanoke/);
  await expect
    .poll(() => state.requests.some((r) => r.query.includes("city=Roanoke")))
    .toBe(true);
  await page.goBack();
  await expect(page).toHaveURL(/city=Blacksburg/);
  await expect(page.getByLabel("City", { exact: true })).toHaveValue(
    "Blacksburg",
  );
  await page.goForward();
  await expect(page.getByLabel("City", { exact: true })).toHaveValue("Roanoke");
  await page.getByRole("link", { name: event.name, exact: true }).click();
  await page.getByRole("link", { name: "Back to filtered events" }).click();
  await expect(page).toHaveURL(/\?city=Roanoke&from=2026-03-08$/);
  await page.reload();
  await expect(page.getByLabel("From date")).toHaveValue("2026-03-08");
});

test("event provider alerts label a historical seed match", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/events/1");
  await expect(page.getByText(/Get an in-app match/)).toBeVisible();
  await page.getByLabel("Alert me at or below (USD)").fill("15");
  await page.getByRole("button", { name: "Set alert" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Alert saved. A stored price matched your target." }),
  ).toBeVisible();
  expect(state.alerts[0].event_id).toBe(1);
  await page.getByRole("link", { name: "View alerts", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Provider-price alerts" }),
  ).toBeVisible();
  await expect(
    page.getByText(/Previously matched.*Illustrative seed estimate/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Resume", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText(/Previously matched.*Illustrative seed estimate/),
  ).toBeVisible();
});

test("event provider alerts evaluate immediately and preserve history through pause, resume and reset", async ({
  page,
}, info) => {
  const state = await setup(page);
  state.alertPrice = { ...price, source: "demo-seller-a" };
  await login(page, "/events/1");
  await expect(page.getByText(/This does not hold tickets/)).toBeVisible();
  await page.getByLabel("Alert me at or below (USD)").fill("20");
  await page.getByRole("button", { name: "Set alert", exact: true }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "A stored price matched your target" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "View alerts", exact: true }).click();
  const row = page.locator(".account-row");
  await expect(row).toContainText("Active");
  await expect(row).toContainText("Previously matched $12.50 USD");
  await expect(row).toContainText("Illustrative seed estimate");
  await page.screenshot({
    path: info.outputPath("event-alert-history.png"),
    fullPage: true,
  });
  // Losing the current offer does not erase an already recorded match.
  state.alertPrice = null;
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(row).toContainText("Paused");
  await expect(row).toContainText("Previously matched $12.50 USD");
  await page.getByRole("button", { name: "Resume", exact: true }).click();
  await expect(row).toContainText("Active");
  await expect(row).toContainText("Previously matched $12.50 USD");
  await page.getByRole("button", { name: "Reset alert", exact: true }).click();
  await expect(row).not.toContainText("Previously matched");
  await expect(
    page.getByRole("button", { name: "Reset alert", exact: true }),
  ).toHaveCount(0);
  state.alertPrice = { ...price, min_price: 8 };
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await page.getByRole("button", { name: "Resume", exact: true }).click();
  await expect(row).toContainText("Previously matched $8.00 USD");
  state.alertPrice = { ...price, min_price: 7 };
  await page.getByRole("button", { name: "Reset alert", exact: true }).click();
  await expect(row).toContainText("Previously matched $7.00 USD");
  await page.getByRole("button", { name: "Delete alert", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "No price alerts yet." }),
  ).toBeVisible();
});

test("event alert validation, duplicate creation and failed lifecycle mutations remain retryable", async ({
  page,
}, info) => {
  const state = await setup(page);
  await login(page, "/events/1");
  const input = page.getByLabel("Alert me at or below (USD)");
  for (const value of ["0", "-1", "1.005", "100000000"]) {
    await input.fill(value);
    await page.getByRole("button", { name: "Set alert", exact: true }).click();
    expect(
      state.requests.filter((r) => r.path === "/alerts" && r.method === "POST"),
    ).toHaveLength(0);
  }
  let createFails = true;
  await page.route("**/api/alerts", (route) =>
    route.request().method() === "POST" && createFails
      ? route.fulfill({ status: 503, json: { detail: "unavailable" } })
      : route.fallback(),
  );
  await input.fill("20");
  await page.getByRole("button", { name: "Set alert", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "server couldn’t" }),
  ).toBeVisible();
  expect(state.alerts).toHaveLength(0);
  createFails = false;
  await page.getByRole("button", { name: "Set alert", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "A stored price matched" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Set alert", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "already have an alert" }),
  ).toBeVisible();
  expect(state.alerts).toHaveLength(1);
  await page.getByRole("link", { name: "View alerts", exact: true }).click();
  let mutationFails = true;
  await page.route("**/api/alerts/8/pause", (route) =>
    mutationFails
      ? route.fulfill({ status: 503, json: { detail: "unavailable" } })
      : route.fallback(),
  );
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("server couldn’t");
  await expect(page.locator(".account-row")).toContainText("Active");
  mutationFails = false;
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(page.locator(".account-row")).toContainText("Paused");
  let deleteFails = true;
  await page.route("**/api/alerts/8", (route) =>
    deleteFails
      ? route.fulfill({ status: 503, json: { detail: "unavailable" } })
      : route.fallback(),
  );
  await page.getByRole("button", { name: "Delete alert", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("server couldn’t");
  await expect(page.locator(".account-row")).toHaveCount(1);
  await page.screenshot({
    path: info.outputPath("event-alert-mutation-error.png"),
    fullPage: true,
  });
  deleteFails = false;
  await page.getByRole("button", { name: "Delete alert", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "No price alerts yet." }),
  ).toBeVisible();
});

test("expired event-alert actions clear private rows before another account signs in", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/events/1");
  await page.getByLabel("Alert me at or below (USD)").fill("20");
  await page.getByRole("button", { name: "Set alert", exact: true }).click();
  await page.getByRole("link", { name: "View alerts", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toBeVisible();
  await page.route("**/api/alerts/8/pause", (route) =>
    route.fulfill({ status: 401, json: { detail: "Not authenticated" } }),
  );
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toHaveCount(0);
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  state.user = { ...user, id: 2, display_name: "Another alert fan" };
  state.alerts = [];
  await login(page, "/alerts");
  await expect(
    page.getByRole("heading", { name: "No price alerts yet." }),
  ).toBeVisible();
});

test("a late private alert response cannot appear after logout and account switching", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/events/1");
  const oldAlert = {
    id: 8,
    event_id: 1,
    movie_id: null,
    item_name: "Previous account private alert",
    target_price: 20,
    currency: "USD",
    is_active: true,
    triggered_at: recorded,
    triggered_price: price,
  };
  let release,
    entered,
    finished,
    delayed = false;
  const gate = new Promise((resolve) => (release = resolve)),
    started = new Promise((resolve) => (entered = resolve)),
    done = new Promise((resolve) => (finished = resolve));
  await page.route("**/api/alerts", async (route) => {
    if (route.request().method() !== "GET" || delayed) return route.fallback();
    delayed = true;
    entered();
    await gate;
    await route.fulfill({ json: [oldAlert] });
    finished();
  });
  await page.goto("/alerts");
  await started;
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  state.user = { ...user, id: 2, display_name: "New alert fan" };
  state.alerts = [];
  await login(page, "/alerts");
  await expect(
    page.getByRole("heading", { name: "No price alerts yet." }),
  ).toBeVisible();
  release();
  await done;
  await expect(
    page.getByRole("heading", { name: oldAlert.item_name, exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "No price alerts yet." }),
  ).toBeVisible();
});

test("shared event filters restore effective queries, pagination and detail return after reload", async ({
  page,
}) => {
  const state = await setup(page);
  state.eventTotal = 41;
  const search =
    "q=Database&city=Blacksburg&category=Music&sort=price&from=2026-11-01&to=2026-11-01&offset=20";
  await page.goto(`/?${search}`);
  await expect(page.getByLabel("Search events")).toHaveValue("Database");
  await expect(page.getByLabel("City", { exact: true })).toHaveValue(
    "Blacksburg",
  );
  await expect(page.getByLabel("Category")).toHaveValue("Music");
  await expect(page.getByLabel("Sort by")).toHaveValue("price");
  await expect(page.getByLabel("From date")).toHaveValue("2026-11-01");
  await expect(page.getByLabel("To date")).toHaveValue("2026-11-01");
  await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
  const lastQuery = () =>
    Object.fromEntries(
      new URLSearchParams(
        state.requests.filter((r) => r.path === "/events").at(-1)?.query,
      ),
    );
  await expect.poll(lastQuery).toEqual({
    q: "Database",
    city: "Blacksburg",
    category: "Music",
    sort: "price",
    start: "2026-11-01T04:00:00.000Z",
    end: "2026-11-02T04:59:59.999Z",
    offset: "20",
    limit: "20",
  });
  await page.reload();
  await expect(page.getByLabel("To date")).toHaveValue("2026-11-01");
  await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect.poll(() => lastQuery().offset).toBe("40");
  await expect(page.getByText("Page 3", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Next", exact: true }),
  ).toBeDisabled();
  await page.goBack();
  await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
  await page.goForward();
  await expect(page.getByText("Page 3", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Previous", exact: true }).click();
  await expect.poll(() => lastQuery().offset).toBe("20");
  await page.getByRole("link", { name: event.name, exact: true }).click();
  await page.reload();
  await page.getByRole("link", { name: "Back to filtered events" }).click();
  await expect(page).toHaveURL(`/?${search}`);
  await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
});

test("event text drafts avoid request and history floods and every filter resets pagination", async ({
  page,
}) => {
  const state = await setup(page);
  state.eventTotal = 41;
  await page.goto("/?offset=20");
  await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
  const count = state.requests.filter((r) => r.path === "/events").length;
  const historyLength = await page.evaluate(() => history.length);
  await page.getByLabel("Search events").pressSequentially("Database");
  await page
    .getByLabel("City", { exact: true })
    .pressSequentially("Blacksburg");
  expect(state.requests.filter((r) => r.path === "/events")).toHaveLength(
    count,
  );
  expect(await page.evaluate(() => history.length)).toBe(historyLength);
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect
    .poll(() => state.requests.filter((r) => r.path === "/events").length)
    .toBe(count + 1);
  await expect(page).toHaveURL("/?q=Database&city=Blacksburg");
  await expect(page.getByText("Page 1", { exact: true })).toBeVisible();
  await page.goBack();
  await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Search events")).toHaveValue("");
  await expect(page.getByLabel("City", { exact: true })).toHaveValue("");
  await page.goForward();
  await expect(page.getByLabel("City", { exact: true })).toHaveValue(
    "Blacksburg",
  );
  for (const [label, value, select] of [
    ["Category", "Sports", true],
    ["Sort by", "price", true],
    ["From date", "2026-11-01", false],
    ["To date", "2026-11-02", false],
  ]) {
    await page.goto("/?q=Database&offset=20");
    await expect(page.getByText("Page 2", { exact: true })).toBeVisible();
    const input = page.getByLabel(label);
    if (select) await input.selectOption(value);
    else await input.fill(value);
    await expect(page.getByText("Page 1", { exact: true })).toBeVisible();
    await expect(page).not.toHaveURL(/offset=/);
    await expect(page.getByLabel("Search events")).toHaveValue("Database");
  }
  await page
    .getByRole("button", { name: "Clear filters", exact: true })
    .click();
  await expect(page).toHaveURL("/");
  await expect(page.getByLabel("To date")).toHaveValue("");
  await expect(page.getByLabel("Sort by")).toHaveValue("date");
});

test("malformed event links normalize without leaking private state and reversed dates remain recoverable", async ({
  page,
}, info) => {
  const state = await setup(page);
  await page.goto(
    "/?q=+Database+&q=ignored&city=+Blacksburg+&category=unknown&sort=bogus&from=2027-02-29&to=bad&offset=-20&hold=private&token=private",
  );
  await expect(page).toHaveURL("/?q=Database&city=Blacksburg");
  await expect(page.getByLabel("Category")).toHaveValue("");
  await expect(page.getByLabel("Sort by")).toHaveValue("date");
  await expect(page.getByLabel("From date")).toHaveValue("");
  await expect
    .poll(() => state.requests.filter((r) => r.path === "/events").length)
    .toBeGreaterThan(0);
  for (const req of state.requests.filter((r) => r.path === "/events")) {
    const query = new URLSearchParams(req.query);
    expect(query.get("sort")).toBe("date");
    expect(
      query.has("hold") ||
        query.has("token") ||
        query.has("start") ||
        query.has("end"),
    ).toBe(false);
  }
  for (const offset of ["0", "1.5", "Infinity", "1000001"]) {
    await page.goto(`/?sort=date&offset=${offset}`);
    await expect(page).toHaveURL("/");
    await expect(
      page.getByRole("heading", { name: event.name, exact: true }),
    ).toBeVisible();
  }
  await page.goto(
    `/?q=${"a".repeat(201)}&city=${"b".repeat(101)}&offset=00020`,
  );
  await expect(page.getByLabel("Search events")).toHaveValue("a".repeat(200));
  await expect(page.getByLabel("City", { exact: true })).toHaveValue(
    "b".repeat(100),
  );
  await expect(page).toHaveURL(
    `/?q=${"a".repeat(200)}&city=${"b".repeat(100)}&offset=20`,
  );
  const count = state.requests.filter((r) => r.path === "/events").length;
  await page.goto("/?from=2026-11-02&to=2026-11-01");
  await expect(page.getByRole("alert")).toContainText("on or after");
  expect(state.requests.filter((r) => r.path === "/events")).toHaveLength(
    count,
  );
  await expect(page.getByLabel("From date")).toHaveValue("2026-11-02");
  await page.screenshot({
    path: info.outputPath("event-filter-reversed-dates.png"),
    fullPage: true,
  });
  await page.getByLabel("To date").fill("2026-11-02");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toBeVisible();
  await expect(page).toHaveURL("/?from=2026-11-02&to=2026-11-02");
});

test("bookable event cards show local ticket prices separately from provider estimates", async ({
  page,
}, info) => {
  await setup(page);
  await page.route("**/api/events?**", (route) =>
    route.fulfill({
      json: {
        items: [
          {
            ...event,
            booking_enabled: true,
            booking_price: 40,
            cheapest_price: null,
            currency: null,
          },
        ],
        total: 1,
        offset: 0,
        limit: 20,
      },
    }),
  );
  await page.goto("/");
  await expect(page.locator(".event-card")).toContainText("From $40.00 USD");
  await expect(page.locator(".event-card")).not.toContainText(
    "Price unavailable",
  );
  await expect(
    page.getByRole("link", { name: "View tickets", exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("local-ticket-price.png"),
    fullPage: true,
  });
});
