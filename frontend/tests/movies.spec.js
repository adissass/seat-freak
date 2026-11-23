import { test, expect } from "@playwright/test";

async function capture(page, name, testInfo) {
  await page.evaluate(() => document.fonts.ready);
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    .toBe(true);
  await page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true, animations: "disabled" });
}

function trackErrors(page) {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  return errors;
}

const summary = (page) => page.locator(".showtime-summary");

test("movies nav, catalog, detail and filtered nearby showtimes form one flow", async ({ page }, testInfo) => {
  const errors = trackErrors(page);
  await page.goto("/");
  await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Movies" }).click();
  await expect(page.getByRole("heading", { name: "Now showing. Nearby." })).toBeVisible();
  await expect(page.locator(".movie-card")).toHaveCount(6);
  await capture(page, "movies", testInfo);

  await page.getByLabel("Search movies").fill("signal");
  await page.getByRole("button", { name: "Find movies" }).click();
  await expect(page).toHaveURL(/q=signal/);
  await expect(page.locator(".movie-card")).toHaveCount(1);
  await page.getByRole("link", { name: "Signal Over Blue Ridge", exact: true }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Signal Over Blue Ridge" })).toBeVisible();
  await expect(page.locator(".movie-facts")).toContainText("1 hr 58 min");
  await expect(page.locator(".movie-facts")).toContainText("Nov 13, 2026");
  await expect(summary(page)).toHaveText("3 showtimes at 2 theaters near Blacksburg");
  const rows = page.locator(".showtime-row");
  await expect(rows.first()).toContainText("7:00 PM ET");
  await expect(rows.first()).toContainText("IMAX");
  await expect(rows.first()).toContainText("$19.50");
  await capture(page, "movie-detail", testInfo);

  await page.getByLabel("Distance").selectOption("10");
  await expect(summary(page)).toHaveText("2 showtimes at 1 theater near Blacksburg");
  await expect(page.locator(".showtime-theater h3")).toHaveText(["Regal New River Valley"]);

  await page.getByLabel("Day").selectOption({ index: 1 });
  await expect(summary(page)).toHaveText("1 showtime at 1 theater near Blacksburg");
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("4:30 PM ET");
  await expect(rows.first()).toContainText("3D");

  await page.getByLabel("Day").selectOption({ index: 0 });
  await page.getByLabel("ZIP code", { exact: true }).fill("24015");
  await page.getByRole("button", { name: "Update ZIP code" }).click();
  await page.getByLabel("Distance").selectOption("5");
  await expect(page).toHaveURL(/zip=24015/);
  await expect(page.locator(".showtime-theater h3")).toHaveText(["Grandin Theatre"]);
  await expect(errors).toEqual([]);
});

test("genre filter, empty catalog results and recovery", async ({ page }) => {
  await page.goto("/movies");
  await page.getByLabel("Genre").selectOption("Family");
  await expect(page.locator(".movie-card h3")).toHaveText(["The Long Haul Home", "Paper Lanterns"]);
  await page.getByLabel("Search movies").fill("zzz");
  await page.getByRole("button", { name: "Find movies" }).click();
  await expect(page.getByText("No movies match that search.")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.locator(".movie-card")).toHaveCount(6);
  await expect(page.getByLabel("Genre")).toHaveValue("all");
});

test("empty showtime results offer a wider search", async ({ page }) => {
  await page.goto("/movies/lanterns?radius=5");
  await expect(summary(page)).toContainText("No showtimes within 5 miles of Blacksburg");
  await page.getByRole("button", { name: "Search within 50 miles" }).click();
  await expect(summary(page)).toHaveText("1 showtime at 1 theater near Blacksburg");
});

test("unsupported radius values in the URL fall back to the default distance", async ({ page }) => {
  for (const radius of ["-1", "100", "abc", ""]) {
    await page.goto(`/movies/signal?radius=${radius}`);
    await expect(page.getByLabel("Distance")).toHaveValue("25");
    await expect(summary(page)).toHaveText("3 showtimes at 2 theaters near Blacksburg");
    await page.reload();
    await expect(page.getByLabel("Distance")).toHaveValue("25");
  }
  for (const [radius, text] of [
    ["5", "No showtimes within 5 miles of Blacksburg"],
    ["10", "2 showtimes at 1 theater near Blacksburg"],
    ["25", "3 showtimes at 2 theaters near Blacksburg"],
    ["50", "3 showtimes at 2 theaters near Blacksburg"],
  ]) {
    await page.goto(`/movies/signal?radius=${radius}`);
    await expect(page.getByLabel("Distance")).toHaveValue(radius);
    await expect(summary(page)).toContainText(text);
  }
});

test("invalid movie ids and locations recover without a backend", async ({ page }, testInfo) => {
  await page.goto("/movies/not-a-movie");
  await expect(page.getByText("This movie isn’t showing.")).toBeVisible();
  await page.getByRole("button", { name: "Browse movies" }).click();
  await expect(page).toHaveURL(/\/movies$/);

  await page.goto("/movies/night-shift");
  const zip = page.getByLabel("ZIP code", { exact: true });
  await zip.fill("24");
  await expect(page.getByText("Enter a 5-digit ZIP code.")).toBeVisible();
  await expect(zip).toHaveAttribute("aria-invalid", "true");
  await zip.fill("99999");
  await page.getByRole("button", { name: "Update ZIP code" }).click();
  await expect(page.getByText("We don’t have showtimes near 99999 yet.")).toBeVisible();
  await capture(page, "unknown-zip", testInfo);
  await page.getByRole("button", { name: "Use 24060 (Blacksburg)" }).click();
  await expect(summary(page)).toContainText("near Blacksburg");
});

test("missing posters, metadata and prices fall back visibly", async ({ page }, testInfo) => {
  await page.goto("/movies");
  const kestrel = page.locator(".movie-card", { hasText: "Untitled Kestrel Project" });
  await expect(kestrel.getByRole("img", { name: "No poster for Untitled Kestrel Project" })).toBeVisible();
  await expect(kestrel).toContainText("Release date not announced");
  await expect(kestrel).toContainText("Genres not listed");
  await expect(page.getByRole("img", { name: "Poster for Signal Over Blue Ridge" })).toBeVisible();

  await page.goto("/movies/kestrel");
  await expect(page.locator(".movie-facts")).toContainText("Not announced");
  await expect(page.locator(".movie-facts")).toContainText("Not listed");
  await expect(page.getByText("No synopsis yet.")).toBeVisible();

  await page.goto("/movies/stage-fright?zip=24015&radius=5");
  const row = page.locator(".showtime-row").first();
  await expect(row).toContainText("9:45 PM ET");
  await expect(row).toContainText("Price unavailable");
  await expect(row).not.toContainText("$0");
  await capture(page, "price-unavailable", testInfo);
});

test("movie controls are labelled, keyboard reachable and show focus", async ({ page }) => {
  await page.goto("/movies/signal");
  await page.getByLabel("ZIP code", { exact: true }).focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Update ZIP code" })).toBeFocused();
  await page.keyboard.press("Tab");
  const radius = page.getByLabel("Distance");
  await expect(radius).toBeFocused();
  expect(await radius.evaluate((el) => getComputedStyle(el).outlineStyle !== "none" || getComputedStyle(el).boxShadow !== "none")).toBe(true);
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Day")).toBeFocused();
});
