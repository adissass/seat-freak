import { test, expect } from "@playwright/test";

const API = "http://api.seatfreak.test/api";
const TOKEN_KEY = "seatfreak.accessToken";

const b64 = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
const jwt = (secondsFromNow = 3600) =>
  `${b64({ alg: "HS256", typ: "JWT" })}.${b64({ sub: "5", exp: Math.floor(Date.now() / 1000) + secondsFromNow })}.signature`;

const account = {
  id: 5,
  email: "sam@example.com",
  display_name: "Sam Rivera",
  home_city: "Blacksburg",
  is_admin: false,
  created_at: "2026-11-01T12:00:00Z",
};

const eventDetail = {
  id: 7, name: "Hokies vs. Cavaliers", description: null, starts_at: "2026-11-28T17:00:00Z", time_tba: false,
  timezone: "America/New_York", status: "scheduled", category: "Football", parent_category: "Sports", image_url: null,
  venue: { id: 1, name: "Lane Stadium", address: null, city: "Blacksburg", state: "VA", postal_code: null, latitude: null, longitude: null },
  performers: [], sources: [], price_history: [],
};

/**
 * Fake auth API. `me` decides /auth/me replies, and `logins` records login attempts. Passwords are only compared, never
 * recorded.
 */
async function fakeApi(page, { me = () => ({ body: account }), token = jwt(), register } = {}) {
  const calls = [];
  await page.route(`${API}/**`, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    calls.push({ path, method: request.method(), auth: request.headers()["authorization"] ?? null });
    let reply = { status: 404, body: { detail: "Not Found" } };
    if (path === "/api/auth/login") {
      const { password } = request.postDataJSON();
      reply = password === "correct horse" ? { body: { access_token: token, token_type: "bearer" } } : { status: 401, body: { detail: "Invalid email or password" } };
    } else if (path === "/api/auth/me") {
      const authorized = request.headers()["authorization"] === `Bearer ${token}`;
      reply = authorized ? me(calls.filter((c) => c.path === "/api/auth/me").length) : { status: 401, body: { detail: "Not authenticated" } };
    } else if (path === "/api/auth/register") {
      reply = register ? register(request.postDataJSON()) : { status: 201, body: account };
    } else if (path === "/api/events") {
      reply = { body: { total: 0, limit: 12, offset: 0, items: [] } };
    } else if (path === "/api/events/7") {
      reply = { body: eventDetail };
    }
    await route.fulfill({ status: reply.status ?? 200, contentType: "application/json", body: JSON.stringify(reply.body) });
  });
  return calls;
}

const stored = (page) => page.evaluate((key) => window.sessionStorage.getItem(key), TOKEN_KEY);
const header = (page) => page.locator(".site-header");

test("sign in returns to the event that asked for it, and the token lives in sessionStorage only", async ({ page }, testInfo) => {
  const calls = await fakeApi(page);
  await page.goto("/events/7");
  await page.getByRole("button", { name: "Sign in to save" }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Fevents%2F7$/);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("login.png"), fullPage: true });

  await page.getByLabel("Email").fill("sam@example.com");
  await page.getByLabel("Password").fill("correct horse");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/events\/7$/);
  await expect(header(page).getByRole("link", { name: "Account: Sam Rivera" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save event" })).toBeDisabled();
  await page.screenshot({ path: testInfo.outputPath("signed-in.png") });
  expect(await stored(page)).toBeTruthy();
  expect(await page.evaluate(() => window.localStorage.length)).toBe(0);
  expect(page.url()).not.toContain("access_token");
  expect(calls.filter((c) => c.path === "/api/events").every((c) => c.auth === null)).toBe(true);
});

test("invalid credentials show the API message without redirecting or storing anything", async ({ page }) => {
  await fakeApi(page);
  await page.goto("/login?next=/account");
  await page.getByLabel("Email").fill("sam@example.com");
  await page.getByLabel("Password").fill("wrong password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password");
  await expect(page).toHaveURL(/\/login\?next=\/account$/);
  await expect(page.getByLabel("Password")).toHaveValue("");
  await expect(page.getByText("Your session expired")).toHaveCount(0);
  expect(await stored(page)).toBeNull();
});

test("forms validate before sending and are usable from the keyboard", async ({ page }) => {
  const calls = await fakeApi(page);
  await page.goto("/register");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Enter a name to show on your account.")).toBeVisible();
  await expect(page.getByText("Enter an email address like name@example.com.")).toBeVisible();
  await expect(page.getByText("Use at least 8 characters.")).toBeVisible();
  await expect(page.getByLabel("Name")).toHaveAttribute("aria-invalid", "true");
  expect(calls.filter((c) => c.path.startsWith("/api/auth"))).toEqual([]);

  await page.getByLabel("Name").focus();
  await page.keyboard.type("Sam Rivera");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Email")).toBeFocused();
  await page.keyboard.type("sam@example.com");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Password")).toBeFocused();
  await page.keyboard.type("correct horse");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/$/);
  await expect(header(page).getByRole("link", { name: "Account: Sam Rivera" })).toBeVisible();
  expect(calls.filter((c) => c.path.startsWith("/api/auth")).map((c) => c.path)).toEqual([
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/me",
  ]);
});

test("registration conflicts and validation errors from the API are shown", async ({ page }) => {
  let reply = { status: 409, body: { detail: "Email is already registered" } };
  await fakeApi(page, { register: () => reply });
  await page.goto("/register");
  await page.getByLabel("Name").fill("Sam Rivera");
  await page.getByLabel("Email").fill("sam@example.com");
  await page.getByLabel("Password").fill("correct horse");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert")).toHaveText("Email is already registered");

  reply = { status: 422, body: { detail: [{ loc: ["body", "email"], msg: "value is not a valid email address", input: "sam@example.com" }] } };
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert")).toHaveText("Some of those details aren’t valid. value is not a valid email address.");
  await expect(page).toHaveURL(/\/register$/);
});

test("a stored session is verified with /auth/me before account data is shown", async ({ page }) => {
  const token = jwt();
  const calls = await fakeApi(page, { token });
  await page.addInitScript(([key, value]) => window.sessionStorage.setItem(key, value), [TOKEN_KEY, token]);
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Your account." })).toBeVisible();
  await expect(page.locator(".account-facts")).toContainText("sam@example.com");
  await expect(page.locator(".account-facts")).toContainText("Blacksburg");
  expect(calls.find((c) => c.path === "/api/auth/me").auth).toBe(`Bearer ${token}`);
});

test("a rejected stored session is cleared and the user is asked to sign in, without loops", async ({ page }) => {
  await fakeApi(page);
  await page.addInitScript(([key, value]) => {
    if (!window.sessionStorage.getItem("seeded")) {
      window.sessionStorage.setItem(key, value);
      window.sessionStorage.setItem("seeded", "1");
    }
  }, [TOKEN_KEY, jwt()]);
  await page.route(`${API}/auth/me`, (route) => route.fulfill({ status: 401, contentType: "application/json", body: '{"detail":"Not authenticated"}' }));
  await page.goto("/account");
  await expect(page).toHaveURL(/\/login\?next=%2Faccount$/);
  await expect(page.getByText("Your session expired. Sign in again to continue.")).toBeVisible();
  expect(await stored(page)).toBeNull();
  await page.waitForTimeout(500);
  await expect(page).toHaveURL(/\/login\?next=%2Faccount$/);
});

test("a protected request that returns 401 signs out and returns to the same page after sign-in", async ({ page }) => {
  const token = jwt();
  let expired = true;
  await fakeApi(page, { token, me: (n) => (expired && n > 1 ? { status: 401, body: { detail: "Not authenticated" } } : { body: account }) });
  await page.addInitScript(([key, value]) => window.sessionStorage.getItem(key) ?? window.sessionStorage.setItem(key, value), [TOKEN_KEY, token]);
  await page.goto("/account");
  await expect(page).toHaveURL(/\/login\?next=%2Faccount$/);
  await expect(page.getByText("Your session expired. Sign in again to continue.")).toBeVisible();
  await expect(header(page).getByRole("link", { name: "Sign in" })).toBeVisible();
  expect(await stored(page)).toBeNull();

  expired = false;
  await page.getByLabel("Email").fill("sam@example.com");
  await page.getByLabel("Password").fill("correct horse");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.getByRole("heading", { name: "Your account." })).toBeVisible();
});

test("the session ends when the token's expiry passes", async ({ page }) => {
  await fakeApi(page, { token: jwt(6) });
  await page.goto("/login");
  await page.getByLabel("Email").fill("sam@example.com");
  await page.getByLabel("Password").fill("correct horse");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(header(page).getByRole("link", { name: "Account: Sam Rivera" })).toBeVisible();
  await expect(header(page).getByRole("link", { name: "Sign in" })).toBeVisible({ timeout: 12000 });
  expect(await stored(page)).toBeNull();
});

test("sign out clears the token and protected pages ask to sign in again", async ({ page }) => {
  await fakeApi(page);
  await page.goto("/login?next=/account");
  await page.getByLabel("Email").fill("sam@example.com");
  await page.getByLabel("Password").fill("correct horse");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Your account." })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(header(page).getByRole("link", { name: "Sign in" })).toBeVisible();
  expect(await stored(page)).toBeNull();
  await page.goto("/account");
  await expect(page).toHaveURL(/\/login\?next=%2Faccount$/);
  await expect(page.getByText("Your session expired")).toHaveCount(0);
});

test("return-to targets stay inside the app", async ({ page }) => {
  await fakeApi(page);
  for (const next of ["//evil.example/x", "https://evil.example/", "/\\evil.example", "/login", "javascript:alert(1)"]) {
    await page.goto(`/login?next=${encodeURIComponent(next)}`);
    await page.getByLabel("Email").fill("sam@example.com");
    await page.getByLabel("Password").fill("correct horse");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL("/");
    await page.evaluate((key) => window.sessionStorage.removeItem(key), TOKEN_KEY);
  }
});

test("without sessionStorage, sign-in still works and explains that reload signs out", async ({ page }) => {
  await fakeApi(page);
  await page.addInitScript(() => {
    Object.defineProperty(window, "sessionStorage", { get() { throw new DOMException("blocked", "SecurityError"); } });
  });
  await page.goto("/login");
  await expect(page.getByText("This browser blocks session storage, so reloading the page will sign you out.")).toBeVisible();
  await page.getByLabel("Email").fill("sam@example.com");
  await page.getByLabel("Password").fill("correct horse");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(header(page).getByRole("link", { name: "Account: Sam Rivera" })).toBeVisible();
});

test("when the API can't verify a stored session, account data stays hidden until retry succeeds", async ({ page }) => {
  const token = jwt();
  let down = true;
  await fakeApi(page, { token });
  await page.addInitScript(([key, value]) => window.sessionStorage.setItem(key, value), [TOKEN_KEY, token]);
  await page.route(`${API}/auth/me`, (route) => (down ? route.abort("connectionrefused") : route.fallback()));
  await page.goto("/account");
  await expect(page.getByText("We couldn’t check your account.")).toBeVisible();
  await expect(page.getByText("sam@example.com")).toHaveCount(0);
  down = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", { name: "Your account." })).toBeVisible();
});
