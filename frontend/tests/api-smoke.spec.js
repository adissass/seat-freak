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

test("committed seed renders catalog, seller eligibility and movie showtimes", async ({
  page,
}) => {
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
    page.getByRole("heading", { name: "Find a showing." }),
  ).toBeVisible();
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
