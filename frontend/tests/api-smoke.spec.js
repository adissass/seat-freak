import { test, expect } from "@playwright/test";

const target = process.env.SEATFREAK_SMOKE_API?.replace(/\/+$/, "");
test.skip(
  !target,
  "Set SEATFREAK_SMOKE_API to a disposable migrated/seeded backend",
);

test.beforeEach(async ({ page }) => {
  // Forward real requests/responses; only bypass cross-origin restrictions on the test server ports.
  await page.route("http://api.seatfreak.test/api/**", async (route) => {
    const response = await route.fetch({
      url: route
        .request()
        .url()
        .replace("http://api.seatfreak.test/api", target),
    });
    await route.fulfill({
      response,
      headers: { ...response.headers(), "access-control-allow-origin": "*" },
    });
  });
});

test.afterEach(async ({ page }) => {
  // Let real API forwarding finish before Playwright disposes its request context.
  await page.unrouteAll({ behavior: "wait" });
});

test("admin creates bounded mixed inventory, links a screening and reviews stored sales", async ({
  page,
  request,
}, testInfo) => {
  test.setTimeout(90000);
  const capture = async (name, locator) => {
    await page.evaluate(() => document.fonts.ready);
    const path = testInfo.outputPath(`${name}.png`);
    if (locator) await locator.screenshot({ path });
    else await page.screenshot({ path, fullPage: true });
    await testInfo.attach(name, { path, contentType: "image/png" });
  };
  await page.goto("/login?returnTo=%2Fadmin%2Fbooking");
  await page.getByLabel("Email", { exact: true }).fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("admin12345");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Venues & layouts" }),
  ).toBeVisible();
  const token = await page.evaluate(() =>
    sessionStorage.getItem("seatfreak.accessToken"),
  );
  const headers = { Authorization: `Bearer ${token}` };
  const form = (name) => page.getByRole("form", { name, exact: true });
  const venueName = `Admin Demo Hall ${crypto.randomUUID().slice(0, 8)}`;
  await page.getByLabel("Venue name", { exact: true }).fill(venueName);
  await page.getByLabel("Street address").fill("49 Main Street");
  await page.getByLabel("City", { exact: true }).fill("Blacksburg");
  await page.getByLabel("Venue capacity").fill("4");
  const savedVenue = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname.endsWith("/admin/booking/venues") &&
      r.request().method() === "POST",
  );
  await form("Create venue")
    .getByRole("button", { name: "Create venue", exact: true })
    .click();
  const venue = await (await savedVenue).json();
  await expect(
    page.getByRole("heading", { name: `Sections at ${venueName}` }),
  ).toBeVisible();
  await page.getByLabel("Section name", { exact: true }).fill("Balcony");
  await page.getByLabel("Admission type").selectOption("assigned");
  await page.getByLabel("Section capacity").fill("2");
  const assignedResponse = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname.endsWith(`/venues/${venue.id}/sections`) &&
      r.request().method() === "POST",
  );
  await form("Create section")
    .getByRole("button", { name: "Create section", exact: true })
    .click();
  const assigned = await (await assignedResponse).json();
  for (const number of ["1", "2"]) {
    await page.getByLabel("Row label", { exact: true }).fill("A");
    await page.getByLabel("Seat label", { exact: true }).fill(number);
    await form("Add seat")
      .getByRole("button", { name: "Add seat", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: `Row A · Seat ${number}`, exact: true }),
    ).toBeVisible();
  }
  await capture(
    "01-admin-assigned-layout-desktop",
    page.locator(".admin-section").first(),
  );
  await page.getByRole("button", { name: "New section", exact: true }).click();
  await page.getByLabel("Section name", { exact: true }).fill("Floor");
  await page.getByLabel("Admission type").selectOption("ga");
  await page.getByLabel("Section capacity").fill("2");
  const gaResponse = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname.endsWith(`/venues/${venue.id}/sections`) &&
      r.request().method() === "POST",
  );
  await form("Create section")
    .getByRole("button", { name: "Create section", exact: true })
    .click();
  const ga = await (await gaResponse).json();
  await page.getByRole("button", { name: "Events", exact: true }).click();
  const eventName = `Admin Demo Concert ${crypto.randomUUID().slice(0, 8)}`;
  await page.getByLabel("Event name", { exact: true }).fill(eventName);
  await page.getByLabel("Venue ID", { exact: true }).fill(String(venue.id));
  await page
    .getByLabel("Start time (your local time)")
    .fill(new Date(Date.now() + 10 * 86400000).toISOString().slice(0, 16));
  await page.getByLabel("Display timezone (IANA)").fill("America/New_York");
  await page.getByLabel("Allow resale").selectOption("true");
  const eventResponse = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname.endsWith("/admin/booking/events") &&
      r.request().method() === "POST",
  );
  await form("Create event")
    .getByRole("button", { name: "Create event", exact: true })
    .click();
  const event = await (await eventResponse).json();
  for (const section of [assigned, ga]) {
    await page
      .getByLabel("Section ID", { exact: true })
      .fill(String(section.id));
    await page.getByLabel("Unit price (USD)").fill("15.00");
    await form("Allocate section")
      .getByRole("button", { name: "Allocate section", exact: true })
      .click();
    await expect(page.locator(".admin-allocations")).toContainText(
      `Section #${section.id}`,
    );
  }
  await page
    .getByRole("button", { name: "Publish inventory", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Inventory published", exact: true }),
  ).toBeDisabled();
  await capture(
    "02-admin-published-inventory-desktop",
    page.locator(".admin-section").first(),
  );
  expect(
    (
      await request.post(`${target}/admin/booking/events/${event.id}/publish`, {
        headers,
      })
    ).ok(),
  ).toBe(true);
  const inventory = await (
    await request.get(`${target}/booking/events/${event.id}/inventory`)
  ).json();
  expect(inventory.booking_state).toBe("bookable");
  expect(inventory.sections.reduce((sum, s) => sum + s.capacity, 0)).toBe(4);
  expect(
    inventory.sections.reduce((sum, s) => sum + s.available_quantity, 0),
  ).toBe(4);
  await page.getByRole("link", { name: "View booking inventory" }).click();
  await expect(page.getByRole("button", { name: /, available,/ })).toHaveCount(
    2,
  );
  await capture("03-admin-created-customer-inventory-desktop");
  // A real cancellation remains visible in reports without returning that unit to stock.
  const held = await (
    await request.post(`${target}/booking/holds`, {
      headers,
      data: { kind: "ga", event_id: event.id, section_id: ga.id, quantity: 1 },
    })
  ).json();
  const cancelled = await (
    await request.post(`${target}/booking/orders`, {
      headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
      data: { hold_ids: held.holds.map((h) => h.id) },
    })
  ).json();
  expect(
    (
      await request.post(`${target}/booking/orders/${cancelled.id}/cancel`, {
        headers,
      })
    ).ok(),
  ).toBe(true);
  // Configure an existing, unlinked seed screening through the same UI.
  const screenings = await (
    await request.get(`${target}/admin/booking/screenings?limit=100`, {
      headers,
    })
  ).json();
  const show = screenings.items.find(
    (s) => s.venue_id && !s.event_id && Date.parse(s.starts_at) > Date.now(),
  );
  expect(show).toBeTruthy();
  const sections = await (
    await request.get(
      `${target}/admin/booking/venues/${show.venue_id}/sections`,
      { headers },
    )
  ).json();
  const movieEvent = await (
    await request.post(`${target}/admin/booking/events`, {
      headers,
      data: {
        name: "Admin Demo Screening",
        venue_id: show.venue_id,
        starts_at: show.starts_at,
        timezone: "America/New_York",
        event_type: "movie",
        max_tickets_per_user: 4,
        resale_enabled: false,
      },
    })
  ).json();
  expect(
    (
      await request.put(
        `${target}/admin/booking/events/${movieEvent.id}/sections`,
        { headers, data: { section_id: sections.items[0].id, price: "9.00" } },
      )
    ).ok(),
  ).toBe(true);
  await page.goto("/admin/booking");
  await page.getByRole("button", { name: "Events", exact: true }).click();
  // Seed events exceed one page; paging must expose newly created configurations.
  while (
    !(await page
      .getByRole("button", {
        name: new RegExp(`Admin Demo Screening · Draft · #${movieEvent.id}$`),
      })
      .count())
  ) {
    await page.getByRole("button", { name: "Next event", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "Next event", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("status").filter({ hasText: "Loading…" }),
    ).toHaveCount(0);
  }
  await page
    .getByRole("button", {
      name: new RegExp(`Admin Demo Screening · Draft · #${movieEvent.id}$`),
    })
    .click();
  const selectShow = page.getByRole("button", {
    name: new RegExp(`Screening #${show.id}$`),
  });
  await expect(
    page.getByRole("status").filter({ hasText: "Loading…" }),
  ).toHaveCount(0);
  while (!(await selectShow.count())) {
    await page
      .getByRole("button", { name: "Next screening", exact: true })
      .click();
    await expect(
      page.getByRole("status").filter({ hasText: "Loading…" }),
    ).toHaveCount(0);
  }
  await selectShow.click();
  await form("Link screening")
    .getByRole("button", { name: "Link screening", exact: true })
    .click();
  await expect(selectShow).toContainText(`Event #${movieEvent.id}`);
  await page
    .getByRole("button", { name: "Publish inventory", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Inventory published", exact: true }),
  ).toBeDisabled();
  await capture(
    "04-admin-linked-screening-desktop",
    page.locator(".admin-section").first(),
  );
  await page.getByRole("button", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("table")).toBeVisible();
  const report = await (
    await request.get(`${target}/admin/booking/reports`, {
      headers,
      params: {
        start: new Date(Date.now() - 86400000).toISOString(),
        end: new Date(Date.now() + 86400000).toISOString(),
      },
    })
  ).json();
  expect(
    report.items.reduce((n, r) => n + r.completed_primary_orders, 0),
  ).toBeGreaterThan(0);
  expect(
    report.items.reduce((n, r) => n + r.completed_resale_orders, 0),
  ).toBeGreaterThan(0);
  expect(
    report.items.find((r) => r.event_id === event.id).cancelled_orders,
  ).toBe(1);
  await capture("05-admin-reports-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await capture("06-admin-reports-mobile");
  const regular = await (
    await request.post(`${target}/auth/login`, {
      data: { email: "demo@example.com", password: "password123" },
    })
  ).json();
  expect(
    (
      await request.get(`${target}/admin/booking/reports`, {
        headers: { Authorization: `Bearer ${regular.access_token}` },
      })
    ).status(),
  ).toBe(403);
});

test("committed seed renders catalog, seller eligibility and movie showtimes", async ({
  page,
  request,
}, testInfo) => {
  await page.goto("/");
  await expect(page.locator(".event-card").first()).toBeVisible();
  await page
    .getByLabel("Search events", { exact: true })
    .fill("Demo: Sold-Out Seller");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page
    .getByRole("link", { name: "Demo: Sold-Out Seller", exact: true })
    .click();
  await expect(
    page.getByRole("list", { name: "Provider status" }),
  ).toContainText("demo-seller-a · Not selling");
  await expect(page.locator(".comparison-panel")).toContainText(
    "demo-seller-b",
  );
  await expect(page.getByRole("link", { name: "Choose offer" })).toHaveCount(0);
  await page.goto("/movies");
  await expect(page.locator(".event-card").first()).toBeVisible();
  await page
    .getByRole("link", { name: "Find showtimes", exact: true })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { name: "Showtimes & tickets" }),
  ).toBeVisible();
  await expect(page.locator(".showtime-row").first()).toBeVisible();
  const moviePath = new URL(page.url()).pathname;
  const [firstShow] = await (
    await request.get(`${target}${moviePath}/showtimes`)
  ).json();
  await page.goto(`${moviePath}?zip=00000`);
  await expect(page.getByRole("alert")).toContainText(
    "No known theaters or venues",
  );
  await expect(page.locator(".showtime-row")).toHaveCount(0);
  await page.locator(".showtimes-section").screenshot({
    path: testInfo.outputPath("movie-seeded-unknown-location.png"),
  });
  await page.getByLabel("ZIP code").fill("24060");
  await page.getByLabel("Radius (miles)").fill("200");
  const day = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "America/New_York",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(firstShow.starts_at));
  await page.getByLabel("Day", { exact: true }).fill(day);
  const response = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname.endsWith("/showtimes") &&
      new URL(r.url()).searchParams.get("zip") === "24060",
  );
  await page
    .getByRole("button", { name: "Find showtimes", exact: true })
    .click();
  const filtered = await response;
  expect(filtered.status()).toBe(200);
  const rows = await filtered.json();
  expect(rows.length).toBeGreaterThan(0);
  await expect(page.locator(".showtime-row")).toHaveCount(rows.length);
  await page.locator(".showtimes-section").screenshot({
    path: testInfo.outputPath("movie-seeded-filtered-showtimes.png"),
  });
  await page.reload();
  await expect(page.getByLabel("Day", { exact: true })).toHaveValue(day);
  await expect(page.getByLabel("Radius (miles)")).toHaveValue("200");
  await page.goto(`${moviePath}?day=1900-01-01`);
  await expect(page.getByRole("alert")).toContainText("within a year");
  await page
    .getByRole("button", { name: "Clear showtime filters", exact: true })
    .click();
  await expect(page.locator(".showtime-row").first()).toBeVisible();
});

test("registration, explicit login, reload and logout use the real API", async ({
  page,
}, testInfo) => {
  await page.clock.install({ time: new Date() });
  const capture = async (name) => {
    const path = testInfo.outputPath(`${name}.png`);
    await page.screenshot({ path, fullPage: true });
    await testInfo.attach(name, { path, contentType: "image/png" });
  };
  const mutations = [];
  page.on("request", (request) => {
    if (request.method() === "POST")
      mutations.push(new URL(request.url()).pathname);
  });
  const email = `smoke-${crypto.randomUUID()}@example.com`;
  const destination = "/saved?from=account-check";
  await page.goto(destination);
  await page
    .getByRole("banner")
    .getByRole("link", { name: "Sign in", exact: true })
    .click();
  await page.getByRole("link", { name: "New here? Create an account" }).click();
  await page.getByLabel("Your name").fill("Account Demo");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("smoke-password");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Your account is ready." }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  await capture("01-registration-ready-desktop");
  await page
    .getByRole("main")
    .getByRole("link", { name: "Sign in", exact: true })
    .click();
  // A duplicate registration returns a real backend error without signing in.
  const loginUrl = page.url();
  await page.getByRole("link", { name: "New here? Create an account" }).click();
  await page.getByLabel("Your name").fill("Account Demo");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("smoke-password");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.getByRole("alert")).toHaveText(
    "Email is already registered",
  );
  await page.goto(loginUrl);
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  await page.getByLabel("Password", { exact: true }).press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password");
  await page.getByLabel("Password", { exact: true }).fill("");
  await capture("02-invalid-login-desktop");
  await page.getByLabel("Password", { exact: true }).fill("smoke-password");
  await page.getByLabel("Password", { exact: true }).press("Enter");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await expect(page).toHaveURL(
    new RegExp(`${destination.replace("?", "\\?")}$`),
  );
  await page.reload();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await capture("03-restored-account-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture("04-restored-account-mobile");
  const expiry = await page.evaluate(() => {
    const token = sessionStorage.getItem("seatfreak.accessToken");
    return JSON.parse(
      atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")),
    ).exp;
  });
  await page.clock.fastForward(expiry * 1000 - Date.now() + 1000);
  await expect(
    page.getByRole("status").filter({ hasText: "Your session expired" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  await capture("05-expired-session-mobile");
  // The test clock advanced only the browser; sign in again against the real server.
  await page.clock.setFixedTime(new Date());
  await page
    .getByRole("main")
    .getByRole("link", { name: "Sign in", exact: true })
    .click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("smoke-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
  await capture("06-signed-out-mobile");
  expect(
    mutations.every((path) =>
      ["/api/auth/register", "/api/auth/login"].includes(path),
    ),
  ).toBe(true);
});

test("seeded assigned, GA and linked movie bookings persist; competing buyers have one winner", async ({
  page,
  request,
  browser,
}, testInfo) => {
  const capture = async (name) => {
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all(
        document
          .getAnimations()
          .filter((a) => a.effect?.getTiming().iterations !== Infinity)
          .map((a) => a.finished.catch(() => {})),
      );
    });
    const path = testInfo.outputPath(`${name}.png`);
    await page.screenshot({ path, fullPage: true });
    await testInfo.attach(name, { path, contentType: "image/png" });
  };
  const account = async (name) => {
    const email = `booking-${crypto.randomUUID()}@example.com`;
    const response = await request.post(`${target}/auth/register`, {
      data: { email, password: "booking-smoke-password", display_name: name },
    });
    expect(response.status()).toBe(201);
    return email;
  };
  const login = async (tab, email, path) => {
    await tab.goto(`/login?returnTo=${encodeURIComponent(path)}`);
    await tab.getByLabel("Email", { exact: true }).fill(email);
    await tab
      .getByLabel("Password", { exact: true })
      .fill("booking-smoke-password");
    await tab.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(tab.getByRole("button", { name: "Sign out" })).toBeVisible();
  };
  const lookup = async (q) => {
    const response = await request.get(`${target}/events`, { params: { q } });
    expect(response.ok()).toBe(true);
    const data = await response.json();
    expect(data.items).toHaveLength(1);
    return data.items[0];
  };
  const assigned = await lookup("Demo: Assigned Seats");
  const ga = await lookup("Demo: General Admission");
  const email = await account("Booking Demo");
  await login(page, email, `/events/${assigned.id}`);
  await page.getByRole("link", { name: "Choose tickets", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Choose your tickets." }),
  ).toBeVisible();
  const available = page.getByRole("button", { name: /, available,/ });
  await available.nth(0).click();
  await available.nth(1).click();
  await capture("01-assigned-selection-desktop");
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("heading", { name: "These tickets are on hold." }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeEnabled();
  await capture("02-held-quote-desktop");
  const heldCheckout = page.url();
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  await page.reload();
  const unfinished = page.getByRole("complementary", { name: "Unfinished checkout" });
  await expect(unfinished).toContainText("2 tickets held");
  await capture("08-resume-checkout-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture("09-resume-checkout-mobile");
  await unfinished.getByRole("link", { name: "Resume checkout" }).click();
  await expect(page).toHaveURL(heldCheckout);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  const receipt = page.url();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: assigned.name, exact: true }),
  ).toBeVisible();
  await expect(page.locator(".booking-lines")).toContainText("Row A");
  await capture("03-confirmation-desktop");
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  await expect(page.locator(".owned-ticket")).toHaveCount(2);
  await expect(page.locator(".owned-ticket").first()).toContainText(
    "$40.00 recorded",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await capture("04-my-tickets-mobile");
  await page.goto(receipt);
  await page
    .getByRole("button", { name: "Cancel booking", exact: true })
    .click();
  await page.getByRole("button", { name: "Confirm cancellation" }).click();
  await expect(
    page.getByRole("heading", { name: "Booking cancelled." }),
  ).toBeVisible();
  await capture("05-cancelled-booking-mobile");
  await page.goto(`/book/events/${ga.id}`);
  await page.getByLabel("GA quantity").selectOption("2");
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeEnabled();
  await capture("06-ga-hold-mobile");
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  const movies = await (
    await request.get(`${target}/movies`, { params: { limit: 100 } })
  ).json();
  let movieId;
  for (const movie of movies.items) {
    const shows = await (
      await request.get(`${target}/movies/${movie.id}/showtimes`, {
        params: { limit: 200 },
      })
    ).json();
    if (shows.some((show) => show.booking_event_id !== null)) {
      movieId = movie.id;
      break;
    }
  }
  expect(
    movieId,
    "seed includes a configured screening linked to a catalog movie",
  ).toBeTruthy();
  await page.goto(`/movies/${movieId}`);
  await expect(
    page.getByRole("link", { name: "Choose local tickets" }).first(),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Choose local tickets" })
    .first()
    .click();
  await expect(
    page.getByRole("heading", { name: "Choose your tickets." }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: /, available,/ })
    .first()
    .click();
  await capture("07-movie-selection-mobile");
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  // A second account cannot read the first account's persisted receipt.
  const otherEmail = await account("Another Buyer");
  const context = await browser.newContext({
    baseURL: "http://127.0.0.1:4176",
    viewport: { width: 1440, height: 1000 },
  });
  const other = await context.newPage();
  await other.route("http://api.seatfreak.test/api/**", async (route) => {
    const response = await route.fetch({
      url: route
        .request()
        .url()
        .replace("http://api.seatfreak.test/api", target),
    });
    await route.fulfill({
      response,
      headers: { ...response.headers(), "access-control-allow-origin": "*" },
    });
  });
  try {
    await login(other, otherEmail, new URL(receipt).pathname);
    await expect(other.getByRole("alert")).toContainText("Order not found");
    await page.goto(`/book/events/${assigned.id}`);
    await other.goto(`/book/events/${assigned.id}`);
    const choice = page.getByRole("button", { name: /, available,/ }).first();
    const label = await choice.getAttribute("aria-label");
    await choice.click();
    await other.getByRole("button", { name: label, exact: true }).click();
    await Promise.all([
      page.getByRole("button", { name: "Hold selected tickets" }).click(),
      other.getByRole("button", { name: "Hold selected tickets" }).click(),
    ]);
    await expect
      .poll(
        async () =>
          Number(
            await page
              .getByRole("heading", { name: "These tickets are on hold." })
              .isVisible(),
          ) +
          Number(
            await other
              .getByRole("heading", { name: "These tickets are on hold." })
              .isVisible(),
          ),
      )
      .toBe(1);
    const winner = (await page
      .getByRole("heading", { name: "These tickets are on hold." })
      .isVisible())
      ? page
      : other;
    const loser = winner === page ? other : page;
    await expect(loser.getByRole("alert")).toContainText(
      "Selection unavailable",
    );
    await winner
      .getByRole("button", { name: "Release holds and choose again" })
      .click();
  } finally {
    await context.close();
  }
});

test("owner lists a ticket, buyer completes resale, and both histories retain the same ticket", async ({
  page,
  request,
}, testInfo) => {
  const capture = async (name) => {
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all(
        document
          .getAnimations()
          .filter((a) => a.effect?.getTiming().iterations !== Infinity)
          .map((a) => a.finished.catch(() => {})),
      );
    });
    const path = testInfo.outputPath(`${name}.png`);
    await page.screenshot({ path, fullPage: true });
    await testInfo.attach(name, { path, contentType: "image/png" });
  };
  const account = async (name) => {
    const email = `resale-${crypto.randomUUID()}@example.com`;
    expect(
      (
        await request.post(`${target}/auth/register`, {
          data: {
            email,
            password: "resale-smoke-password",
            display_name: name,
          },
        })
      ).status(),
    ).toBe(201);
    return email;
  };
  const login = async (email, path) => {
    await page.goto(`/login?returnTo=${encodeURIComponent(path)}`);
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page
      .getByLabel("Password", { exact: true })
      .fill("resale-smoke-password");
    const response = page.waitForResponse(
      (r) =>
        new URL(r.url()).pathname.endsWith("/auth/login") &&
        r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    const token = (await (await response).json()).access_token;
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
    return token;
  };
  const seller = await account("Resale Seller"),
    buyer = await account("Resale Buyer");
  const events = await (
    await request.get(`${target}/events`, {
      params: { q: "Demo: General Admission" },
    })
  ).json();
  const event = events.items[0];
  const sellerToken = await login(seller, `/book/events/${event.id}`);
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  await expect(page.locator(".owned-ticket")).toHaveCount(1);
  const form = page.getByRole("form", { name: /List ticket/ });
  const ticketId = Number(
    (await form.getAttribute("aria-label")).match(/\d+/)[0],
  );
  await form.locator("input").fill("55.00");
  await form
    .getByRole("button", { name: "List for resale", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Your resale listings." }),
  ).toBeVisible();
  await page.getByLabel(/Resale price for offer/).fill("60.00");
  await page.getByRole("button", { name: "Update price", exact: true }).click();
  await expect(page.locator(".owned-ticket .price")).toHaveText("$60.00");
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toBeVisible();
  await capture("01-owner-listing-desktop");
  const mine = await (
    await request.get(`${target}/booking/resales/mine`, {
      headers: { Authorization: `Bearer ${sellerToken}` },
    })
  ).json();
  const offer = mine.items[0];
  expect(offer.ticket_id).toBe(ticketId);
  await page.getByRole("button", { name: "Sign out" }).click();
  const buyerToken = await login(buyer, `/resale?event_id=${event.id}`);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(
    page.getByRole("button", { name: "Hold resale ticket" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toBeVisible();
  await capture("02-marketplace-mobile");
  await page.getByRole("button", { name: "Hold resale ticket" }).click();
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeEnabled();
  await expect(page.getByRole("region", { name: "Held quote" })).toContainText(
    "$60.00",
  );
  expect(
    (
      await request.patch(`${target}/booking/resales/${offer.id}`, {
        headers: { Authorization: `Bearer ${sellerToken}` },
        data: { price: "65.00" },
      })
    ).status(),
  ).toBe(409);
  await capture("03-resale-hold-mobile");
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  await page.reload();
  await expect(page.locator(".booking-lines")).toContainText(
    `Resale transfer · Ticket ${ticketId}`,
  );
  await expect(
    page.getByRole("region", { name: "Recorded booking" }),
  ).toContainText("$60.00");
  await capture("04-transferred-receipt-mobile");
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  await expect(page.locator(".owned-ticket")).toContainText(
    `Ticket #${ticketId} · Owned`,
  );
  await expect(page.locator(".owned-ticket")).toContainText("$60.00 recorded");
  await capture("05-buyer-ticket-mobile");
  const owned = await (
    await request.get(`${target}/booking/tickets`, {
      headers: { Authorization: `Bearer ${buyerToken}` },
    })
  ).json();
  expect(owned.items.map((t) => t.id)).toEqual([ticketId]);
  await page.getByRole("button", { name: "Sign out" }).click();
  await login(seller, "/my-tickets");
  await expect(
    page.getByRole("heading", { name: "Your next night starts here." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Booking history", exact: true }),
  ).toBeVisible();
  await expect(page.locator("#booking-history")).toContainText("$25.00");
  await capture("06-seller-history-mobile");
  await page
    .getByRole("link", { name: "Manage resale listings", exact: true })
    .click();
  await expect(page.getByText("Owner resale · sold")).toBeVisible();
});

test("saved events persist beside movies and remain isolated between real accounts", async ({
  page,
  request,
}, testInfo) => {
  const events = await (
    await request.get(`${target}/events`, {
      params: { q: "Demo: Assigned Seats" },
    })
  ).json();
  const event = events.items[0];
  expect(event).toBeTruthy();
  const movies = await (
    await request.get(`${target}/movies`, { params: { limit: 1 } })
  ).json();
  const movie = movies.items[0];
  expect(movie).toBeTruthy();
  const email = `saved-event-${crypto.randomUUID()}@example.com`;
  expect(
    (
      await request.post(`${target}/auth/register`, {
        data: {
          email,
          password: "saved-event-password",
          display_name: "Saved Event Fan",
        },
      })
    ).status(),
  ).toBe(201);
  await page.goto(`/events/${event.id}`);
  await page
    .getByRole("link", { name: "Sign in to save", exact: true })
    .click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("saved-event-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(`/events/${event.id}`);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toBeVisible();
  const token = await page.evaluate(() =>
    sessionStorage.getItem("seatfreak.accessToken"),
  );
  const headers = { Authorization: `Bearer ${token}` };
  await page.goto("/movies");
  const movieCard = page
    .locator(".event-card")
    .filter({
      has: page.getByRole("heading", { name: movie.title, exact: true }),
    });
  await movieCard
    .getByRole("button", { name: `Save ${movie.title}`, exact: true })
    .click();
  await expect(
    movieCard.getByRole("button", {
      name: `Unsave ${movie.title}`,
      exact: true,
    }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(
    movieCard.getByRole("button", {
      name: `Unsave ${movie.title}`,
      exact: true,
    }),
  ).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await movieCard
    .locator("img")
    .evaluateAll((images) =>
      Promise.all(images.map((image) => image.decode().catch(() => {}))),
    );
  await movieCard.screenshot({
    path: testInfo.outputPath("movie-catalog-seeded-desktop.png"),
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await movieCard.screenshot({
    path: testInfo.outputPath("movie-catalog-seeded-mobile.png"),
  });
  await movieCard
    .getByRole("link", { name: "Find showtimes", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Unsave", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.setViewportSize({ width: 1440, height: 1000 });
  // Restore the mixed server list independently of the catalog/detail controls.
  await page.goto("/saved");
  await expect(page.locator(".event-card")).toHaveCount(2);
  await page.evaluate(() => document.fonts.ready);
  await page
    .locator(".event-card img")
    .evaluateAll((images) =>
      Promise.all(images.map((image) => image.decode().catch(() => {}))),
    );
  await page.screenshot({
    path: testInfo.outputPath("saved-events-seeded-desktop.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: testInfo.outputPath("saved-events-seeded-mobile.png"),
    fullPage: true,
  });
  await page
    .locator(".events-grid > div")
    .filter({ hasText: event.name })
    .getByRole("button", { name: "Remove saved item", exact: true })
    .click();
  await expect(page.locator(".event-card")).toHaveCount(1);
  await expect(page.locator(".event-card")).toContainText(movie.title);
  const saved = await (
    await request.get(`${target}/watchlist`, { headers })
  ).json();
  expect(saved.map((item) => item.item_type)).toEqual(["movie"]);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  const second = `saved-other-${crypto.randomUUID()}@example.com`;
  expect(
    (
      await request.post(`${target}/auth/register`, {
        data: {
          email: second,
          password: "saved-event-password",
          display_name: "Another Event Fan",
        },
      })
    ).status(),
  ).toBe(201);
  await page
    .getByRole("main")
    .getByRole("link", { name: "Sign in", exact: true })
    .click();
  await page.getByLabel("Email", { exact: true }).fill(second);
  await page
    .getByLabel("Password", { exact: true })
    .fill("saved-event-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Nothing saved. Yet." }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: event.name, exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: movie.title, exact: true }),
  ).toHaveCount(0);
});

test("event provider alerts persist and re-evaluate against seeded PostgreSQL prices", async ({
  page,
  request,
}, testInfo) => {
  const events = await (
    await request.get(`${target}/events`, {
      params: { q: "Demo: Price Drop Watch" },
    })
  ).json();
  const event = events.items[0];
  expect(event).toBeTruthy();
  const email = `provider-alert-${crypto.randomUUID()}@example.com`;
  expect(
    (
      await request.post(`${target}/auth/register`, {
        data: {
          email,
          password: "provider-alert-password",
          display_name: "Price Watcher",
        },
      })
    ).status(),
  ).toBe(201);
  await page.goto(
    `/login?returnTo=${encodeURIComponent(`/events/${event.id}`)}`,
  );
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("provider-alert-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByLabel("Alert me at or below (USD)").fill("40");
  await page.getByRole("button", { name: "Set alert", exact: true }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Alert saved. A stored price matched your target." }),
  ).toBeVisible();
  await page.getByRole("link", { name: "View alerts", exact: true }).click();
  const history = page.getByText(
    /Previously matched.*\$38\.00 USD.*Illustrative seed estimate/,
  );
  await expect(history).toBeVisible();
  await page.reload();
  await expect(history).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  for (const [size, width, height] of [
    ["desktop", 1440, 1000],
    ["mobile", 390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.screenshot({
      path: testInfo.outputPath(`provider-alert-seeded-${size}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(
    page.locator(".account-row").filter({ hasText: "Paused" }),
  ).toBeVisible();
  await expect(history).toBeVisible();
  await page.getByRole("button", { name: "Resume", exact: true }).click();
  await expect(
    page.locator(".account-row").filter({ hasText: "Active" }),
  ).toBeVisible();
  await expect(history).toBeVisible();
  await page.getByRole("button", { name: "Reset alert", exact: true }).click();
  await expect(history).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Reset alert", exact: true }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Delete alert", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "No price alerts yet." }),
  ).toBeVisible();
});

test("shared event discovery filters survive reload, history and details against seeded PostgreSQL", async ({
  page,
  request,
}, testInfo) => {
  const events = await (
    await request.get(`${target}/events`, {
      params: { q: "Demo: Price Drop Watch" },
    })
  ).json();
  const event = events.items[0];
  expect(event).toBeTruthy();
  const day = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "America/New_York",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(event.starts_at));
  const filters = new URLSearchParams({
    q: event.name,
    city: event.city,
    category: "Sports",
    sort: "price",
    from: day,
    to: day,
  });
  await page.goto(`/?${filters}`);
  await expect(
    page.getByRole("link", { name: event.name, exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("From date")).toHaveValue(day);
  await expect(page.getByLabel("To date")).toHaveValue(day);
  await page.reload();
  await expect(
    page.getByRole("link", { name: event.name, exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel("City", { exact: true })).toHaveValue(
    event.city,
  );
  await page.evaluate(() => document.fonts.ready);
  for (const [size, width, height] of [
    ["desktop", 1440, 1000],
    ["mobile", 390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.screenshot({
      path: testInfo.outputPath(`event-filters-seeded-${size}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("link", { name: event.name, exact: true }).click();
  await page.reload();
  await page.getByRole("link", { name: "Back to filtered events" }).click();
  await expect(page).toHaveURL(`/?${filters}`);
  await expect(
    page.getByRole("link", { name: event.name, exact: true }),
  ).toBeVisible();
  const unfiltered = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname === "/api/events" &&
      !new URL(r.url()).searchParams.has("q"),
  );
  await page
    .getByRole("button", { name: "Clear filters", exact: true })
    .click();
  expect((await unfiltered).ok()).toBe(true);
  await expect(page.getByLabel("Search events")).toHaveValue("");
  await page.goBack();
  await expect(page.getByLabel("Search events")).toHaveValue(event.name);
  await expect(page.getByLabel("To date")).toHaveValue(day);
  await expect(
    page.getByRole("link", { name: event.name, exact: true }),
  ).toBeVisible();
  await page.goForward();
  await expect(page.getByLabel("Search events")).toHaveValue("");
  await expect(page.getByLabel("From date")).toHaveValue("");
});

test("customer discovery shows local prices and a direct movie ticket action", async ({ page, request }, testInfo) => {
  const events = await (await request.get(`${target}/events`, { params: { q: "Demo: Assigned Seats" } })).json();
  const event = events.items[0];
  expect(event.booking_price).toBe(40);
  expect(event.cheapest_price).toBeNull();
  await page.goto(`/?q=${encodeURIComponent(event.name)}`);
  await expect(page.locator(".event-card")).toContainText("From $40.00 USD");
  await page.getByRole("link", { name: "View tickets", exact: true }).click();
  await expect(page.getByRole("region", { name: "Local tickets" })).toContainText("$40.00");
  await page.evaluate(() => document.fonts.ready);
  for (const [size, width, height] of [["desktop", 1440, 1000], ["mobile", 390, 844]]) {
    await page.setViewportSize({ width, height });
    await page.screenshot({ path: testInfo.outputPath(`event-tickets-${size}.png`), fullPage: true });
  }
  const screenings = await (await request.get(`${target}/events`, { params: { q: "Demo: Movie Screening" } })).json();
  const screeningId = screenings.items[0].id;
  const movies = await (await request.get(`${target}/movies`, { params: { limit: 100 } })).json();
  let movieId;
  for (const movie of movies.items) {
    const shows = await (await request.get(`${target}/movies/${movie.id}/showtimes`)).json();
    if (shows.some(show => show.booking_event_id === screeningId)) { movieId = movie.id; break; }
  }
  expect(movieId).toBeTruthy();
  await page.goto(`/movies/${movieId}`);
  const showing = page.locator(".showtime-row").filter({ has: page.locator(`a[href="/book/events/${screeningId}"]`) });
  await expect(showing).toContainText("Book this showing");
  await expect(showing).toContainText("$9.00");
  await expect(showing).not.toContainText("Price unavailable");
  await showing.screenshot({ path: testInfo.outputPath("movie-booking-mobile.png") });
});
