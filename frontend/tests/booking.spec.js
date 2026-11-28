import { test, expect } from "@playwright/test";

async function setup(page, ga = false) {
  const now = Date.now();
  const event = {
    id: 1,
    name: "Local Booking Night",
    starts_at: new Date(now + 86400000 * 3).toISOString(),
    timezone: "America/New_York",
    time_tba: false,
    status: "scheduled",
    category: "Music",
    parent_category: "Music",
    venue: { name: "Local Hall", city: "Blacksburg" },
    image_url: null,
    description: "Generated inventory.",
    sources: [],
    price_history: [],
  };
  const state = {
    holds: [],
    orders: [],
    keys: [],
    bodies: [],
    posts: [],
    nextHold: 101,
    failPayment: false,
    dropConfirmation: false,
    dropHold: false,
    holdConflict: null,
    confirmConflict: null,
    cancelConflict: false,
    configured: true,
    price: "40.00",
    owner: 1,
    privateReads: 0,
    unauthorized: false,
  };
  const seats = Array.from({ length: 6 }, (_, i) => ({
    ticket_id: i + 1,
    seat_id: i + 11,
    row_number: "A",
    seat_number: String(i + 1),
    price: "40.00",
    availability: i === 5 ? "sold" : "available",
  }));
  const stock = () => ({
    event_id: 1,
    booking_state: state.configured ? "bookable" : "unconfigured",
    reason: state.configured ? null : "not_configured",
    max_tickets_per_user: 4,
    resale_enabled: true,
    currency: "USD",
    server_time: new Date(now).toISOString(),
    sections: [
      {
        section_id: 7,
        name: "Main floor",
        section_type: ga ? "ga" : "assigned",
        capacity: 6,
        price: state.price,
        available_quantity: seats.filter(
          (s) =>
            s.availability === "available" &&
            !state.holds.some(
              (h) => h.ticket_id === s.ticket_id && h.status === "active",
            ),
        ).length,
        seats: ga
          ? []
          : seats.map((s) => ({
              ...s,
              price: state.price,
              availability: state.holds.some(
                (h) => h.ticket_id === s.ticket_id && h.status === "active",
              )
                ? "held"
                : s.availability,
            })),
      },
    ],
  });
  await page.route("http://127.0.0.1:8000/api/**", async (route) => {
    const r = route.request(),
      url = new URL(r.url()),
      path = url.pathname.slice(4),
      body = r.postDataJSON(),
      method = r.method();
    const reply = (json, status = 200) => route.fulfill({ status, json });
    if (method === "POST") state.posts.push({ path, body });
    const userId =
      r.headers().authorization === "Bearer booking-token-2" ? 2 : 1;
    const user = {
      id: userId,
      display_name: `Booking User ${userId}`,
      email: `buyer${userId}@example.com`,
    };
    if (path === "/auth/login")
      return reply({
        access_token: body.email.includes("buyer2")
          ? "booking-token-2"
          : "booking-token",
        token_type: "bearer",
      });
    if (path === "/auth/me") return reply(user);
    if (path === "/watchlist") return reply([]);
    if (path === "/events/1") return reply(event);
    if (path === "/cheapest/events/1") return reply({ by_source: [] });
    if (path === "/booking/events/1/inventory") return reply(stock());
    if (path === "/movies/2")
      return reply({
        id: 2,
        title: "Linked Movie",
        release_date: "2026-01-01",
        runtime_minutes: null,
        overview: "A screening.",
        poster_url: null,
        genres: [],
      });
    if (path === "/movies/2/showtimes")
      return reply(
        [1, null].map((booking_event_id, i) => ({
          showtime_id: i + 1,
          booking_event_id,
          movie_id: 2,
          movie_title: "Linked Movie",
          starts_at: event.starts_at,
          timezone: event.timezone,
          format: "standard",
          theater: {
            id: 1,
            name: i ? "Discovery cinema" : "Local cinema",
            city: "Blacksburg",
            state: "VA",
          },
          distance_miles: null,
          price: null,
          booking_url: null,
        })),
      );
    if (path.startsWith("/booking/")) {
      state.privateReads++;
      if (!r.headers().authorization || state.unauthorized)
        return reply({ detail: "Not authenticated" }, 401);
    }
    if (path === "/booking/holds" && method === "POST") {
      if (state.holdConflict)
        return reply(
          {
            detail: {
              code: state.holdConflict,
              message:
                state.holdConflict === "limit_exceeded"
                  ? "Purchase limit exceeded"
                  : "Selection unavailable",
            },
          },
          409,
        );
      const selected =
        body.kind === "assigned"
          ? body.ticket_ids
          : body.kind === "resale"
            ? [
                state.resales.find((offer) => offer.id === body.resale_id)
                  .ticket_id,
              ]
            : seats
                .filter(
                  (s) =>
                    s.availability === "available" &&
                    !state.holds.some(
                      (h) =>
                        h.ticket_id === s.ticket_id && h.status === "active",
                    ),
                )
                .slice(0, body.quantity)
                .map((s) => s.ticket_id);
      const rows = selected.map((ticket_id) => ({
        id: state.nextHold++,
        ticket_id,
        event_id: 1,
        section_id: 7,
        resale_id: body.kind === "resale" ? body.resale_id : null,
        quoted_price:
          body.kind === "resale"
            ? state.resales.find((offer) => offer.id === body.resale_id).price
            : state.price,
        expires_at: new Date(now + 300000).toISOString(),
        status: "active",
      }));
      state.holds.push(...rows);
      state.owner = userId;
      if (state.dropHold) {
        state.dropHold = false;
        return route.abort("failed");
      }
      return reply(
        {
          holds: rows,
          currency: "USD",
          server_time: new Date(now).toISOString(),
        },
        201,
      );
    }
    if (path === "/booking/holds" && method === "GET") {
      if (userId !== state.owner)
        return reply({ detail: "Holds not found" }, 404);
      return reply({
        holds: state.holds.filter((h) =>
          url.searchParams.getAll("hold_ids").includes(String(h.id)),
        ),
        currency: "USD",
        server_time: new Date(now).toISOString(),
      });
    }
    if (path === "/booking/holds/release") {
      state.holds.forEach((h) => {
        if (body.hold_ids.includes(h.id) && h.status === "active")
          h.status = "cancelled";
      });
      return reply({
        holds: state.holds.filter((h) => body.hold_ids.includes(h.id)),
        currency: "USD",
        server_time: new Date(now).toISOString(),
      });
    }
    if (path === "/booking/orders" && method === "POST") {
      const key = r.headers()["idempotency-key"];
      state.keys.push(key);
      state.bodies.push(body);
      if (state.confirmConflict)
        return reply(
          {
            detail: {
              code: state.confirmConflict,
              message: "Quoted price changed",
            },
          },
          409,
        );
      const previous = state.orders.find((o) => o.key === key);
      if (previous) return reply(previous);
      const holds = state.holds.filter((h) => body.hold_ids.includes(h.id));
      const total = holds
        .reduce((sum, h) => sum + Number(h.quoted_price), 0)
        .toFixed(2);
      const order = {
        id: state.orders.length + 30,
        event_id: 1,
        status: state.failPayment ? "failed" : "completed",
        total_amount: total,
        currency: "USD",
        created_at: new Date(now).toISOString(),
        items: holds.map((h) => ({
          ticket_id: h.ticket_id,
          section_id: 7,
          seat_id: ga ? null : h.ticket_id + 10,
          resale_id: h.resale_id,
          price: h.quoted_price,
        })),
        payment: {
          id: 1,
          amount: total,
          status: state.failPayment ? "failed" : "succeeded",
          payment_method: "simulated",
        },
        key,
      };
      state.orders.push(order);
      holds.forEach((h) => {
        h.status = state.failPayment ? "cancelled" : "completed";
        if (!state.failPayment)
          seats.find((s) => s.ticket_id === h.ticket_id).availability = "sold";
      });
      if (state.dropConfirmation) {
        state.dropConfirmation = false;
        return route.abort("failed");
      }
      return reply(order, 201);
    }
    if (path === "/booking/orders" && method === "GET")
      return reply({
        items: userId === state.owner ? state.orders : [],
        total: userId === state.owner ? state.orders.length : 0,
        offset: 0,
        limit: 20,
      });
    const orderMatch = path.match(/^\/booking\/orders\/(\d+)(\/cancel)?$/);
    if (orderMatch) {
      const order = state.orders.find((o) => o.id === Number(orderMatch[1]));
      if (!order || userId !== state.owner)
        return reply({ detail: "Order not found" }, 404);
      if (orderMatch[2]) {
        if (state.cancelConflict)
          return reply(
            {
              detail: {
                code: "invalid_transition",
                message: "Tickets have active offers or holds",
              },
            },
            409,
          );
        order.status = "cancelled";
        order.items.forEach(
          (i) =>
            (seats.find((s) => s.ticket_id === i.ticket_id).availability =
              "cancelled"),
        );
      }
      return reply(order);
    }
    if (path === "/booking/tickets") {
      const rows =
        userId !== state.owner
          ? []
          : state.orders
              .filter(
                (o) => o.status === "completed" || o.status === "cancelled",
              )
              .flatMap((o) =>
                o.items.map((i) => ({
                  id: i.ticket_id,
                  event_id: 1,
                  event_name: event.name,
                  starts_at: event.starts_at,
                  timezone: event.timezone,
                  venue_name: event.venue.name,
                  section_id: 7,
                  section_name: "Main floor",
                  seat_id: ga ? null : i.ticket_id + 10,
                  row_number: ga ? null : "A",
                  seat_number: ga ? null : String(i.ticket_id),
                  status: o.status === "cancelled" ? "cancelled" : "sold",
                  resale_enabled: true,
                })),
              );
      return reply({ items: rows, total: rows.length, offset: 0, limit: 20 });
    }
    return reply({ detail: "Not found" }, 404);
  });
  return state;
}
async function login(
  page,
  destination = "/book/events/1",
  email = "buyer1@example.com",
) {
  await page.goto(`/login?returnTo=${encodeURIComponent(destination)}`);
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}
async function assignedHold(page) {
  const seat = page.getByRole("button", { name: /Row A, seat 1,/ });
  await seat.focus();
  await page.keyboard.press("Space");
  await expect(seat).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("heading", { name: "These tickets are on hold." }),
  ).toBeVisible();
}
test("assigned seats persist through hold reload, confirmation, My Tickets and cancellation", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page, "/events/1");
  await page.getByRole("link", { name: "Choose tickets", exact: true }).click();
  await expect(
    page.getByRole("button", { name: /Row A, seat 6,/ }),
  ).toBeDisabled();
  await assignedHold(page);
  const key = new URL(page.url()).searchParams.get("booking_key");
  expect(key).toBeTruthy();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "These tickets are on hold." }),
  ).toBeVisible();
  expect(state.keys).toHaveLength(0);
  await page
    .getByRole("button", { name: "Confirm simulated booking" })
    .evaluate((button) => {
      button.click();
      button.click();
    });
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  expect(state.keys).toEqual([key]);
  state.price = "99.00";
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Recorded booking" }),
  ).toContainText("$40.00");
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  await expect(page.locator(".owned-ticket")).toContainText("Row A · Seat 1");
  await expect(page.locator(".owned-ticket")).toContainText("$40.00 recorded");
  await page
    .getByRole("link", { name: "View booking #30", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Cancel booking", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Confirm cancellation", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Booking cancelled." }),
  ).toBeVisible();
  expect(state.orders[0].payment.status).toBe("succeeded");
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  await expect(page.locator(".owned-ticket")).toContainText("Cancelled");
  expect(state.posts.some((p) => p.path === "/orders")).toBe(false);
});

async function resaleSetup(page) {
  const state = await setup(page);
  state.resales = [
    {
      id: 55,
      ticket_id: 1,
      event_id: 1,
      section_id: 7,
      seat_id: 11,
      seller_id: 2,
      price: "32.50",
      currency: "USD",
      status: "active",
      created_at: new Date().toISOString(),
    },
  ];
  await page.route("**/api/booking/resales**", (route) => {
    const request = route.request(),
      path = new URL(request.url()).pathname,
      body = request.postDataJSON();
    const mine = path.endsWith("/mine"),
      method = request.method();
    if (method === "POST" && path.endsWith("resales")) {
      state.resales = [
        { ...state.resales[0], seller_id: 1, price: body.price },
      ];
      return route.fulfill({ status: 201, json: state.resales[0] });
    }
    if (method === "PATCH" || method === "POST") {
      if (state.listingHeld)
        return route.fulfill({
          status: 409,
          json: {
            detail: {
              code: "selection_unavailable",
              message: "A buyer is holding this ticket",
            },
          },
        });
      if (method === "PATCH") state.resales[0].price = body.price;
      else state.resales[0].status = "cancelled";
      return route.fulfill({ json: state.resales[0] });
    }
    const items = state.resales.filter((o) =>
      mine ? o.seller_id === 1 : o.status === "active",
    );
    return route.fulfill({
      json: { items, total: items.length, offset: 0, limit: 20 },
    });
  });
  return state;
}
test("resale uses the existing checkout and can recover a lost confirmation even without primary stock", async ({
  page,
}) => {
  const state = await resaleSetup(page);
  state.dropConfirmation = true;
  await page.route("**/api/booking/events/1/inventory", (route) =>
    route.fulfill({
      json: {
        event_id: 1,
        booking_state: "unavailable",
        reason: "inventory_empty",
        max_tickets_per_user: 4,
        resale_enabled: true,
        server_time: new Date().toISOString(),
        currency: "USD",
        sections: [
          {
            section_id: 7,
            name: "Main floor",
            section_type: "assigned",
            price: "40.00",
            capacity: 1,
            available_quantity: 0,
            seats: [
              {
                ticket_id: 1,
                seat_id: 11,
                row_number: "A",
                seat_number: "1",
                price: "40.00",
                availability: "sold",
              },
            ],
          },
        ],
      },
    }),
  );
  await login(page, "/resale?event_id=1");
  await page.getByRole("button", { name: "Hold resale ticket" }).click();
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeEnabled();
  await expect(page.getByRole("region", { name: "Held quote" })).toContainText(
    "$32.50",
  );
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("button", { name: "Recover booking result" }),
  ).toBeEnabled();
  await page.reload();
  expect(state.keys).toHaveLength(1);
  await page.getByRole("button", { name: "Recover booking result" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  await expect(page.locator(".booking-lines")).toContainText("Resale transfer");
  expect(state.keys[0]).toBe(state.keys[1]);
  expect(state.orders).toHaveLength(1);
});
test("resale expiry and failed payment return to the market for a fresh offer", async ({
  page,
}) => {
  await page.clock.install();
  const state = await resaleSetup(page);
  await login(page, "/resale");
  await page.getByRole("button", { name: "Hold resale ticket" }).click();
  await expect(page.getByRole("timer")).toBeVisible();
  await page.clock.fastForward(301000);
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Release holds and choose again" })
    .click();
  await expect(page).toHaveURL(/\/resale\?event_id=1$/);
  await page.clock.setFixedTime(new Date());
  state.failPayment = true;
  await page.getByRole("button", { name: "Hold resale ticket" }).click();
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Payment didn’t go through." }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Choose tickets for a fresh attempt" }),
  ).toHaveAttribute("href", "/resale?event_id=1");
});
test("owners list, update and cancel from their account; held offers reject changes", async ({
  page,
}) => {
  const state = await resaleSetup(page);
  state.orders = [
    {
      id: 30,
      status: "completed",
      event_id: 1,
      total_amount: "40.00",
      items: [{ ticket_id: 1, price: "40.00", resale_id: null }],
      payment: { status: "succeeded" },
    },
  ];
  await login(page, "/my-tickets");
  await page
    .getByLabel("Resale price for ticket #1", { exact: true })
    .fill("35.00");
  await page
    .getByRole("button", { name: "List for resale", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Your resale listings." }),
  ).toBeVisible();
  state.listingHeld = true;
  await page
    .getByLabel("Resale price for offer #55", { exact: true })
    .fill("36.00");
  await page.getByRole("button", { name: "Update price", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "A buyer is holding this ticket",
  );
  state.listingHeld = false;
  await page.getByRole("button", { name: "Update price", exact: true }).click();
  await expect(page.locator(".owned-ticket .price")).toHaveText("$36.00");
  await page
    .getByRole("button", { name: "Cancel listing", exact: true })
    .click();
  await expect(page.getByText("Owner resale · cancelled")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  await expect(page.getByText("Owner resale · cancelled")).toHaveCount(0);
});
test("GA is bounded, can release holds, and uses a new request for a deliberate new booking", async ({
  page,
}) => {
  const state = await setup(page, true);
  await login(page);
  await expect(page.getByLabel("GA quantity").locator("option")).toHaveCount(4);
  await page.getByLabel("GA quantity").selectOption("2");
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("heading", { name: "These tickets are on hold." }),
  ).toBeVisible();
  const oldKey = new URL(page.url()).searchParams.get("booking_key");
  await page
    .getByRole("button", { name: "Release holds and choose again" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Choose your tickets." }),
  ).toBeVisible();
  expect(state.holds.every((h) => h.status === "cancelled")).toBe(true);
  await page.getByLabel("GA quantity").selectOption("2");
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeEnabled();
  expect(new URL(page.url()).searchParams.get("booking_key")).not.toBe(oldKey);
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  expect(state.orders[0].items).toHaveLength(2);
  await expect(page.locator(".booking-lines")).toContainText(
    "General admission",
  );
});
test("selection and quota conflicts show the server reason without a partial hold", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page);
  await page.getByRole("button", { name: /Row A, seat 1,/ }).click();
  for (const [code, message] of [
    ["selection_unavailable", "Selection unavailable"],
    ["limit_exceeded", "Purchase limit exceeded"],
  ]) {
    state.holdConflict = code;
    await page.getByRole("button", { name: "Hold selected tickets" }).click();
    await expect(page.getByRole("alert")).toContainText(message);
    expect(state.holds).toHaveLength(0);
  }
});
test("lost confirmation can be replayed after reload and hold completion with the original key and body", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page);
  await assignedHold(page);
  state.dropConfirmation = true;
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Couldn’t reach Seat Freak",
  );
  state.configured = false;
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Recover booking result" }),
  ).toBeEnabled();
  expect(state.keys).toHaveLength(1);
  await page.getByRole("button", { name: "Recover booking result" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  expect(state.orders).toHaveLength(1);
  expect(state.keys[0]).toBe(state.keys[1]);
  expect(state.bodies[0]).toEqual(state.bodies[1]);
});

test("an event that becomes unconfigured blocks a new confirmation but keeps hold release available", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page);
  await assignedHold(page);
  state.configured = false;
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeDisabled();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "not available for a new booking" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Release holds and choose again" }),
  ).toBeEnabled();
  expect(state.keys).toHaveLength(0);
});
test("payment failure is a failed persisted result, releases holds and requires fresh selection", async ({
  page,
}) => {
  const state = await setup(page);
  state.failPayment = true;
  await login(page);
  await assignedHold(page);
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Payment didn’t go through." }),
  ).toBeVisible();
  expect(state.holds.every((h) => h.status === "cancelled")).toBe(true);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Payment didn’t go through." }),
  ).toBeVisible();
  state.failPayment = false;
  await page
    .getByRole("link", { name: "Choose tickets for a fresh attempt" })
    .click();
  await assignedHold(page);
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  expect(state.keys[0]).not.toBe(state.keys[1]);
  expect(state.orders[0].status).toBe("failed");
});
test("server-time countdown handles clock skew and expiry without buying automatically", async ({
  page,
}) => {
  await page.clock.install({ time: Date.now() + 5 * 3600000 });
  const state = await setup(page);
  await login(page);
  await assignedHold(page);
  await expect(page.getByRole("timer")).toHaveText(/^[45]:\d\d$/);
  await page.clock.fastForward(301000);
  await expect(page.getByRole("timer")).toHaveText("0:00");
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeDisabled();
  expect(state.orders).toHaveLength(0);
  await page
    .getByRole("button", { name: "Release holds and choose again" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Choose your tickets." }),
  ).toBeVisible();
});
test("stale quotes require release, and cancellation conflicts preserve the recorded booking", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page);
  await assignedHold(page);
  state.confirmConflict = "offer_changed";
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(page.getByRole("alert")).toContainText("Quoted price changed");
  await expect(
    page.getByRole("button", { name: "Recover booking result" }),
  ).toHaveCount(0);
  expect(state.orders).toHaveLength(0);
  state.confirmConflict = null;
  await page
    .getByRole("button", { name: "Release holds and choose again" })
    .click();
  await assignedHold(page);
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  state.cancelConflict = true;
  await page
    .getByRole("button", { name: "Cancel booking", exact: true })
    .click();
  await page.getByRole("button", { name: "Confirm cancellation" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Tickets have active offers or holds",
  );
  expect(state.orders[0].status).toBe("completed");
});
test("expired sessions and switching accounts cannot reuse another account's checkout", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page);
  await assignedHold(page);
  const checkout = page.url();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  const before = state.privateReads;
  await login(
    page,
    new URL(checkout).pathname + new URL(checkout).search,
    "buyer2@example.com",
  );
  await expect(
    page.getByText(/This checkout belongs to another account/),
  ).toBeVisible();
  expect(state.privateReads - before).toBe(0);
  await page.goto("/my-tickets");
  await expect(
    page.getByRole("heading", { name: "Your next night starts here." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await login(page);
  state.unauthorized = true;
  await page.getByRole("button", { name: /Row A, seat 2,/ }).click();
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("heading", { name: "Make it your night." }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
});
test("linked screenings use the same booking route; unconfigured events remain discovery only", async ({
  page,
}) => {
  const state = await setup(page);
  await page.goto("/movies/2");
  await expect(
    page.getByRole("link", { name: "Choose local tickets" }),
  ).toHaveCount(1);
  await expect(
    page.getByText(
      "Discovery only · no local booking configured for this showing.",
    ),
  ).toBeVisible();
  await page.getByRole("link", { name: "Choose local tickets" }).click();
  await expect(page).toHaveURL(/\/book\/events\/1$/);
  state.configured = false;
  await page.goto("/events/1");
  await expect(
    page.getByRole("link", { name: "Choose tickets", exact: true }),
  ).toHaveCount(0);
  await page.goto("/book/events/1");
  await expect(
    page.getByRole("heading", { name: "Discovery only." }),
  ).toBeVisible();
});
test("lost hold acquisition reports uncertainty without retrying or confirming", async ({
  page,
}) => {
  const state = await setup(page);
  await login(page);
  state.dropHold = true;
  await page.getByRole("button", { name: /Row A, seat 1,/ }).click();
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "The hold outcome is unknown" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Hold selected tickets" }),
  ).toBeDisabled();
  expect(state.posts.filter((p) => p.path === "/booking/holds")).toHaveLength(
    1,
  );
  expect(state.orders).toHaveLength(0);
});

test("active checkout survives account-page navigation and reload, and another selection is explicit", async ({
  page,
}, info) => {
  const state = await resaleSetup(page);
  await login(page);
  await assignedHold(page);
  const original = page.url();
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  const notice = page.getByRole("complementary", {
    name: "Unfinished checkout",
  });
  await expect(notice).toContainText("Local Booking Night");
  await expect(notice).toContainText("1 ticket held");
  await page.reload();
  await expect(
    notice.getByRole("link", { name: "Resume checkout" }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("resume-checkout.png"),
    fullPage: true,
  });
  await notice.getByRole("link", { name: "Resume checkout" }).click();
  await expect(page).toHaveURL(original);
  await expect(
    page.getByRole("button", { name: "Confirm simulated booking" }),
  ).toBeEnabled();
  await page.goto("/book/events/1");
  await expect(
    page.getByRole("heading", { name: "You already have tickets on hold" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Hold selected tickets" }),
  ).toHaveCount(0);
  expect(state.holds).toHaveLength(1);
  await page
    .getByRole("button", { name: "Start another booking", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Hold selected tickets" }),
  ).toBeVisible();
  await page.goto("/resale");
  await page
    .getByRole("button", { name: "Hold resale ticket", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Start another booking with this offer" }),
  ).toBeVisible();
  expect(state.holds).toHaveLength(1);
  await page
    .getByRole("link", { name: "Resume checkout", exact: true })
    .click();
  await page.getByRole("button", { name: "Confirm simulated booking" }).click();
  await expect(
    page.getByRole("heading", { name: "Your night is booked." }),
  ).toBeVisible();
  await expect(notice).toHaveCount(0);
});

test("checkout notices honor expiry and disappear on logout and account switching", async ({
  page,
}) => {
  const state = await setup(page, true);
  await login(page);
  await page.getByLabel("GA quantity").selectOption("1");
  await page.getByRole("button", { name: "Hold selected tickets" }).click();
  await expect(
    page.getByRole("heading", { name: "These tickets are on hold." }),
  ).toBeVisible();
  state.holds[0].expires_at = new Date(Date.now() - 1000).toISOString();
  await page.getByRole("link", { name: "My Tickets", exact: true }).click();
  await expect(
    page.getByRole("complementary", { name: "Unfinished checkout" }),
  ).toContainText("Your hold has ended");
  await page.goto("/book/events/1");
  await expect(
    page.getByRole("button", { name: "Hold selected tickets" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("complementary", { name: "Unfinished checkout" }),
  ).toHaveCount(0);
  await login(page, "/my-tickets", "buyer2@example.com");
  await expect(
    page.getByRole("complementary", { name: "Unfinished checkout" }),
  ).toHaveCount(0);
});
