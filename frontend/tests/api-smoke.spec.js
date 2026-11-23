import { test, expect } from "@playwright/test";

// Seeded-API smoke check. Opt in with SEATFREAK_SMOKE_API=http://127.0.0.1:8000/api after
// `alembic upgrade head`, `python -m backend.cli seed` and starting uvicorn. Requests to the placeholder
// host are forwarded to that backend unchanged, so this exercises real responses end to end.
const target = process.env.SEATFREAK_SMOKE_API?.replace(/\/+$/, "");
test.skip(!target, "set SEATFREAK_SMOKE_API to run against a seeded backend");

async function forwardApi(page) {
  await page.route("http://api.seatfreak.test/api/**", async (route) => {
    const url = route.request().url().replace("http://api.seatfreak.test/api", target);
    const response = await route.fetch({ url });
    await route.fulfill({ response, headers: { ...response.headers(), "access-control-allow-origin": "*" } });
  });
}

test("seeded catalog, filters and details render from the real API", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await forwardApi(page);

  await page.goto("/");
  const cards = page.locator(".event-card");
  await expect(cards.first()).toBeVisible();
  await expect(page.getByRole("status").first()).toHaveText(/\d+.* events?/);

  await page.getByLabel("Category").selectOption("Sports");
  await expect(cards.first()).toBeVisible();
  await page.getByLabel("Category").selectOption("all");
  await page.getByLabel("Search events or places").fill("Demo:");
  await page.getByRole("button", { name: "Find events" }).click();
  await expect(page).toHaveURL(/q=Demo/);
  await expect(cards.filter({ hasText: "Demo: Date Set, Time TBA" })).toContainText("Time TBA");
  await expect(cards.filter({ hasText: "Demo: Prices Not Announced" })).toContainText("No current price");

  await page.getByRole("link", { name: "Demo: Sold-Out Seller", exact: true }).click();
  await expect(page).toHaveURL(/\/events\/\d+$/);
  const offers = page.getByRole("list", { name: "Provider offers" }).getByRole("listitem");
  await expect(offers.filter({ hasText: "Demo seller A" })).toContainText("Not selling");
  await expect(offers.filter({ hasText: "Demo seller B" })).toContainText("Lowest available");
  await expect(page.getByRole("button", { name: "Booking coming soon" })).toBeDisabled();
  expect(errors).toEqual([]);
});

test("register, sign in, restore on reload and sign out against the real auth API", async ({ page }) => {
  await forwardApi(page);
  const email = `smoke-${Date.now()}-${test.info().project.name}@example.com`;
  await page.goto("/register?next=/account");
  await page.getByLabel("Name").fill("Smoke Test");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("smoke-test-password");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/account$/);
  await expect(page.locator(".account-facts")).toContainText(email);
  await page.reload();
  await expect(page.locator(".account-facts")).toContainText(email);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.locator(".site-header").getByRole("link", { name: "Sign in" })).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password");
});
