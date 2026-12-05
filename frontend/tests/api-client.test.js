import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

// Compile the real client with a controlled Vite environment; no server or browser required.
async function client(
  env = {
    VITE_DATA_MODE: "api",
    VITE_API_BASE_URL: "http://localhost:8000/api/",
  },
) {
  const source = (
    await readFile(new URL("../src/lib/api.ts", import.meta.url), "utf8")
  ).replaceAll("import.meta.env", `(${JSON.stringify(env)})`);
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ESNext,
    },
  });
  return import(
    `data:text/javascript;base64,${Buffer.from(outputText + `\n// ${Math.random()}`).toString("base64")}`
  );
}
function mockFetch(t, handler) {
  const original = globalThis.fetch;
  globalThis.fetch = handler;
  t.after(() => {
    globalThis.fetch = original;
  });
}

test("movie showtime URLs validate supported controls before requests", async () => {
  const { movieShowtimeFilters } = await client();
  assert.deepEqual(movieShowtimeFilters(new URLSearchParams()), {
    zip: "",
    day: "",
    radius_miles: 25,
  });
  assert.deepEqual(
    movieShowtimeFilters(
      new URLSearchParams("zip=+24060-1234+&day=2028-02-29&radius_miles=01.50"),
    ),
    { zip: "24060-1234", day: "2028-02-29", radius_miles: 1.5 },
  );
  assert.equal(
    movieShowtimeFilters(new URLSearchParams("radius_miles=200")).radius_miles,
    200,
  );
  for (const search of [
    "zip=abc",
    "zip=1234",
    "zip=123456",
    "day=not-a-date",
    "day=2027-02-29",
    "day=2027-04-31",
    "day=0000-01-01",
    "day=2027-1-1",
    "radius_miles=0",
    "radius_miles=0.5",
    "radius_miles=201",
    "radius_miles=Infinity",
    "radius_miles=NaN",
    "radius_miles=0x10",
    "zip=24060&zip=24061",
    "radius_miles=1&radius_miles=2",
    "lat=37",
    "limit=999",
  ]) {
    assert.throws(
      () => movieShowtimeFilters(new URLSearchParams(search)),
      undefined,
      search,
    );
  }
});

async function booking() {
  const source = await readFile(
    new URL("../src/lib/booking.ts", import.meta.url),
    "utf8",
  );
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ESNext,
    },
  });
  return import(
    `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
  );
}
test("booking prices use decimal strings and exact cents", async () => {
  const { bookingCents, bookingMoney } = await booking();
  assert.equal(bookingCents("0.10") + bookingCents("0.20"), 30);
  assert.equal(bookingCents("99999999.99"), 9999999999);
  assert.equal(bookingMoney("40.00"), "$40.00");
  for (const invalid of ["-1", "NaN", "1.001", "1e2", "100000000.00", ""])
    assert.throws(() => bookingCents(invalid));
});
test("booking recovery binds a canonical hold set to the account and never mutates it on retry", async () => {
  const { bookingParams, readBookingIntent } = await booking();
  const intent = {
    userId: 1,
    holdIds: [102, 101],
    key: "original-key",
    attempted: true,
  };
  const params = bookingParams(intent);
  assert.deepEqual(readBookingIntent(params, 1), {
    ...intent,
    holdIds: [101, 102],
  });
  assert.throws(() => readBookingIntent(params, 2), /another account/);
  for (const mutation of [
    (p) => p.append("booking_hold", "101"),
    (p) => p.set("booking_hold", "9007199254740992"),
    (p) => p.append("booking_key", "other"),
    (p) => p.delete("booking_key"),
    (p) => p.set("booking_attempted", "false"),
    (p) => p.set("booking_key", "has space"),
  ]) {
    const changed = new URLSearchParams(params);
    mutation(changed);
    assert.throws(() => readBookingIntent(changed, 1), /invalid/);
  }
  assert.equal(readBookingIntent(new URLSearchParams(), 1), null);
});
test("hold countdown follows server timestamps, elapsed time and inactive states", async () => {
  const { holdSeconds } = await booking();
  const data = {
    server_time: "2026-11-26T12:00:00Z",
    holds: [{ status: "active", expires_at: "2026-11-26T12:05:00Z" }],
  };
  assert.equal(holdSeconds(data, 0), 300);
  assert.equal(holdSeconds(data, 61000), 239);
  assert.equal(holdSeconds(data, 301000), 0);
  assert.equal(
    holdSeconds(
      { ...data, holds: [{ ...data.holds[0], status: "completed" }] },
      0,
    ),
    0,
  );
  assert.equal(holdSeconds({ ...data, server_time: "invalid" }, 0), 0);
});
test("booking conflicts expose the structured server message and code", async (t) => {
  const { api } = await client();
  mockFetch(t, () =>
    Response.json(
      {
        detail: { code: "limit_exceeded", message: "Purchase limit exceeded" },
      },
      { status: 409 },
    ),
  );
  await assert.rejects(
    api("/booking/holds", {
      method: "POST",
      body: { kind: "ga", event_id: 1, section_id: 1, quantity: 2 },
    }),
    (e) =>
      e.status === 409 &&
      e.code === "limit_exceeded" &&
      e.message === "Purchase limit exceeded",
  );
});

test("unusable prices and currencies remain unavailable", async () => {
  const { money } = await client();
  for (const value of [null, NaN, Infinity, -1])
    assert.equal(money(value, "USD"), "Price unavailable");
  assert.equal(money(10, "???"), "Price unavailable");
  assert.equal(money(12.5, "USD"), "$12.50 USD");
});

test("customer timestamps use Eastern Time and bad instants stay unknown", async () => {
  const { when } = await client();
  assert.match(when("2026-11-25T18:00:00Z", "Unknown/Place"), /1:00 PM ET$/);
  assert.equal(when("invalid", "UTC"), "Time unavailable");
  assert.match(
    when("2026-11-25T05:00:00Z", "Unknown/Place", true),
    /Nov 25.*Time TBA/,
  );
});

test("event date ranges include the selected local day across DST", async () => {
  const { eventDateRange } = await client();
  assert.deepEqual(eventDateRange("2026-03-08", "2026-03-08"), {
    start: "2026-03-08T05:00:00.000Z",
    end: "2026-03-09T03:59:59.999Z",
  });
  assert.deepEqual(eventDateRange("2026-11-01", "2026-11-01"), {
    start: "2026-11-01T04:00:00.000Z",
    end: "2026-11-02T04:59:59.999Z",
  });
  assert.deepEqual(eventDateRange("", ""), {});
  assert.throws(() => eventDateRange("2026-02-30", ""), /valid date/);
  assert.throws(
    () => eventDateRange("2026-11-02", "2026-11-01"),
    /on or after/,
  );
});

async function intentHelpers() {
  const source = await readFile(
    new URL("../src/lib/order-intent.ts", import.meta.url),
    "utf8",
  );
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ESNext,
    },
  });
  return import(
    `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
  );
}

test("checkout request identity survives refresh and keeps its original body", async () => {
  const { createOrderIntent, readOrderIntent, withOrderIntent } =
    await intentHelpers();
  const intent = createOrderIntent(1, 21, 3);
  const params = withOrderIntent(
    new URLSearchParams("listing=21&day=2026-11-24"),
    intent,
  );
  const refreshed = new URLSearchParams(params.toString());
  assert.deepEqual(readOrderIntent(refreshed, 1, 21), intent);
  assert.equal(refreshed.get("day"), "2026-11-24");
  assert.equal(intent.quantity, 3);
  assert.match(intent.key, /^[a-f\d-]{36}$/);
});
test("new intentional purchases use distinct request keys", async () => {
  const { createOrderIntent, withOrderIntent, readOrderIntent } =
    await intentHelpers();
  const first = createOrderIntent(1, 21, 2),
    second = createOrderIntent(1, 21, 2);
  assert.notEqual(first.key, second.key);
  const clean = withOrderIntent(
    withOrderIntent(new URLSearchParams("listing=21"), first),
    null,
  );
  assert.equal(clean.toString(), "listing=21");
  assert.equal(readOrderIntent(clean, 1, 21), null);
});
test("recovery cannot retarget a different user or offer", async () => {
  const { createOrderIntent, withOrderIntent, readOrderIntent } =
    await intentHelpers();
  const params = withOrderIntent(
    new URLSearchParams("listing=21"),
    createOrderIntent(1, 21, 2),
  );
  assert.throws(() => readOrderIntent(params, 2, 21), /different account/);
  assert.throws(() => readOrderIntent(params, 1, 22), /different offer/);
});
test("malformed and incomplete purchase identities cannot be retried", async () => {
  const { createOrderIntent, withOrderIntent, readOrderIntent } =
    await intentHelpers();
  assert.throws(() =>
    readOrderIntent(new URLSearchParams("order_key=partial"), 1, 21),
  );
  for (const key of ["", "x".repeat(129), "bad\n", "bad\tkey", "not-ascii-é"]) {
    assert.throws(() =>
      withOrderIntent(new URLSearchParams(), {
        key,
        userId: 1,
        listingId: 21,
        quantity: 2,
      }),
    );
  }
  for (const quantity of [0, 11, 1.5, Number.NaN])
    assert.throws(() => createOrderIntent(1, 21, quantity));
  const repeated = withOrderIntent(
    new URLSearchParams(),
    createOrderIntent(1, 21, 2),
  );
  repeated.append("order_quantity", "3");
  assert.throws(() => readOrderIntent(repeated, 1, 21), /ambiguous/);
});

test("idempotency headers are retained across explicit retries", async (t) => {
  const { api } = await client();
  const attempts = [];
  mockFetch(t, async (_url, init) => {
    attempts.push({
      key: init.headers.get("Idempotency-Key"),
      body: init.body,
    });
    if (attempts.length === 1) throw new TypeError("Response lost");
    return Response.json({ id: 9 });
  });
  const options = {
    method: "POST",
    headers: { "Idempotency-Key": "same-intent" },
    body: { listing_id: 21, quantity: 3 },
  };
  await assert.rejects(api("/orders", options));
  assert.deepEqual(await api("/orders", options), { id: 9 });
  assert.deepEqual(attempts[0], attempts[1]);
});

test("normalizes API base and sends JSON and authorization only when supplied", async (t) => {
  const { api } = await client({
    VITE_DATA_MODE: "api",
    VITE_API_BASE_URL: "http://localhost:8000/api/api/",
  });
  mockFetch(t, async (url, init) => {
    assert.equal(url, "http://localhost:8000/api/orders");
    assert.equal(init.headers.get("Authorization"), "Bearer private-token");
    assert.equal(init.headers.get("Content-Type"), "application/json");
    assert.deepEqual(JSON.parse(init.body), { listing_id: 1, quantity: 3 });
    return Response.json({ id: 9 });
  });
  assert.deepEqual(
    await api("/orders", {
      method: "POST",
      token: "private-token",
      body: { listing_id: 1, quantity: 3 },
    }),
    { id: 9 },
  );
});
test("public requests do not include an authorization header", async (t) => {
  const { api } = await client();
  mockFetch(t, async (_url, init) => {
    assert.equal(init.headers.has("Authorization"), false);
    return Response.json({ items: [] });
  });
  await api("/movies");
});
test("DELETE 204 responses do not need a JSON body", async (t) => {
  const { api } = await client();
  mockFetch(t, async () => new Response(null, { status: 204 }));
  assert.equal(await api("/watchlist/1", { method: "DELETE" }), undefined);
});
test("validation errors expose messages without leaking validation inputs", async (t) => {
  const { api } = await client();
  mockFetch(t, async () =>
    Response.json(
      {
        detail: [
          {
            msg: "Invalid email",
            input: "sensitive@example.com",
            ctx: { secret: "private" },
          },
        ],
      },
      { status: 422 },
    ),
  );
  await assert.rejects(
    api("/auth/login"),
    (error) => error.status === 422 && error.message === "Invalid email",
  );
});
test("server errors and successful non-JSON responses produce readable errors", async (t) => {
  const { api } = await client();
  mockFetch(
    t,
    async () =>
      new Response("Internal credentials must not be displayed", {
        status: 500,
      }),
  );
  await assert.rejects(api("/movies"), /server couldn’t complete/);
  globalThis.fetch = async () => new Response("not json");
  await assert.rejects(api("/movies"), /unreadable response/);
});
test("a failed order request is attempted once and never retried", async (t) => {
  const { api } = await client();
  let requests = 0;
  mockFetch(t, async () => {
    requests++;
    throw new TypeError("Failed to fetch");
  });
  await assert.rejects(
    api("/orders", { method: "POST", body: { listing_id: 1, quantity: 1 } }),
    /Couldn’t reach/,
  );
  assert.equal(requests, 1);
});
test("aborted requests retain their abort identity", async (t) => {
  const { api } = await client();
  mockFetch(t, async () => {
    throw new DOMException("Aborted", "AbortError");
  });
  await assert.rejects(api("/movies"), (error) => error.name === "AbortError");
});
test("401 responses remain distinguishable from login and server errors", async (t) => {
  const { api } = await client();
  mockFetch(t, async () =>
    Response.json({ detail: "Not authenticated" }, { status: 401 }),
  );
  await assert.rejects(
    api("/orders"),
    (error) => error.status === 401 && error.message === "Not authenticated",
  );
});
test("demo mode and invalid configuration never make requests", async (t) => {
  let requests = 0;
  mockFetch(t, async () => {
    requests++;
    return Response.json({});
  });
  for (const env of [
    {},
    { VITE_DATA_MODE: "wrong" },
    { VITE_DATA_MODE: "api" },
  ]) {
    const { api } = await client(env);
    await assert.rejects(api("/movies"));
  }
  assert.equal(requests, 0);
});
test("rejects unsafe identifiers from routes and nested API responses", async (t) => {
  const { id, api } = await client();
  for (const invalid of [
    "1.5",
    "-1",
    "0",
    "1e3",
    "9007199254740993",
    undefined,
  ])
    assert.throws(() => id(invalid));
  assert.equal(id("21"), 21);
  mockFetch(t, async () =>
    Response.json({ items: [{ id: Number.MAX_SAFE_INTEGER + 1 }] }),
  );
  await assert.rejects(api("/movies"), /invalid or unsupported ID/);
});
test("unknown prices stay unknown and quantity math uses integer cents", async () => {
  const { money, cents } = await client();
  assert.equal(money(null), "Price unavailable");
  assert.equal(money(0), "$0.00 USD");
  assert.equal(cents(12.5) * 3, 3750);
  assert.throws(() => cents(-1));
});
test("customer dates use Eastern Time and preserve TBA calendar day", async () => {
  const { when } = await client();
  assert.match(
    when("2026-11-21T00:30:00Z", "America/New_York"),
    /Nov 20, 2026/,
  );
  assert.match(when("2026-11-21T00:30:00Z", null), /Nov 20, 2026.*ET/);
  assert.match(
    when("2026-11-21T00:30:00Z", null, true),
    /Nov 20, 2026 · Time TBA/,
  );
});
test("return destinations stay inside the app", async () => {
  const { safeReturn } = await client();
  const origin = "https://seatfreak.example";
  for (const unsafe of [
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
    "/login",
    "/register",
    "/login/",
    "/REGISTER?returnTo=/saved",
    "/%6cogin",
    "/\n/evil.example",
  ])
    assert.equal(safeReturn(unsafe, origin), "/");
  assert.equal(
    safeReturn("/checkout/events/1?listing=21", origin),
    "/checkout/events/1?listing=21",
  );
});
