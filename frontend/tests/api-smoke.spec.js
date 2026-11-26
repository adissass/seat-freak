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
}) => {
  const email = `smoke-${crypto.randomUUID()}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Your name").fill("Seeded Smoke");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("smoke-password");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Your account is ready." }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Sign in", exact: true }).last().click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("smoke-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  expect(
    await page.evaluate(() => sessionStorage.getItem("seatfreak.accessToken")),
  ).toBeNull();
});
