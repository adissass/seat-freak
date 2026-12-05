import { test, expect } from "@playwright/test";

async function capture(page, name, testInfo) {
  await page.evaluate(() => document.fonts.ready);
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    )
    .toBe(true);
  await page.screenshot({
    path: testInfo.outputPath(`${name}.png`),
    fullPage: true,
    animations: "disabled",
  });
}

test("seller selection and exact totals survive discovery through demo checkout", async ({
  page,
}, testInfo) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await capture(page, "home", testInfo);
  const featured = page.getByRole("region", { name: "Featured demo event" });
  await featured.getByRole("radio", { name: /Seller B/ }).check();
  await featured.getByRole("button", { name: /Choose \$35.00 ticket/ }).click();
  await expect(page).toHaveURL(/listing=hp-b/);
  await expect(page.getByRole("heading", { name: "Hollow Pines Live", level: 1 })).toBeVisible();
  await expect(page.getByRole("radio", { name: /Seller B/ })).toBeChecked();
  await page.getByRole("button", { name: "Save event", exact: true }).click();
  await capture(page, "detail", testInfo);
  await page.getByRole("button", { name: "Continue to demo checkout" }).click();
  await page.getByLabel("Ticket quantity").selectOption("3");
  const summary = page.getByRole("region", { name: "Order summary" });
  await expect(summary.locator(".summary-total")).toContainText("$105.00");
  await capture(page, "checkout", testInfo);
  await page.getByRole("button", { name: "Confirm simulated order" }).click();
  await expect(
    page.getByRole("heading", { name: "You’re on the demo list." }),
  ).toBeVisible();
  const receipt = page.getByRole("region", { name: "Simulated order receipt" });
  await expect(receipt).toContainText("Seller B");
  await expect(receipt).toContainText("$105.00 USD");
  await capture(page, "confirmation", testInfo);
  await page.getByRole("link", { name: /Saved/ }).click();
  await expect(page.locator(".event-card")).toHaveCount(1);
  await page.getByRole("button", { name: "Unsave event" }).click();
  await expect(page.getByText("Nothing saved. Yet.")).toBeVisible();
  await expect(errors).toEqual([]);
});

test("search, categories, sorting, and recovery routes", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Search events or places").fill("Roanoke");
  await page.getByRole("button", { name: "Find events", exact: true }).click();
  await expect(page.locator(".event-card")).toHaveCount(2);
  await page.getByLabel("Category", { exact: true }).selectOption("Music");
  await expect(page.locator(".event-card")).toHaveCount(1);
  await page.getByLabel("Search events or places").fill("no such event");
  await page.getByRole("button", { name: "Find events", exact: true }).click();
  await expect(page.getByText("No events match that search.")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.locator(".event-card")).toHaveCount(6);
  await page.getByLabel("Sort by").selectOption("price");
  await expect(page.locator(".event-card").first()).toContainText(
    "Rails vs. Sentinels",
  );
  await page.goto("/checkout/hollow-pines?listing=invalid");
  await expect(page.getByText("Choose a listing first.")).toBeVisible();
  await page.goto("/confirmation");
  await expect(page.getByText("No demo order to show.")).toBeVisible();
  await page.goto("/events/not-an-event");
  await expect(page.getByText("This page isn’t on the lineup.")).toBeVisible();
});

test("component gallery reuses working controls and keyboard state tabs", async ({
  page,
}, testInfo) => {
  await page.goto("/components");
  await page.getByRole("radio", { name: /Seller B/ }).check();
  await page.getByLabel("Ticket quantity").selectOption("4");
  await expect(page.locator(".summary-total")).toContainText("$140.00");
  await page.getByRole("tab", { name: "Empty", exact: true }).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tab", { name: "Loading" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.getByRole("tab", { name: "Error", exact: true }).click();
  await expect(page.getByRole("tab", { name: "Error", exact: true })).toHaveCSS(
    "color",
    "rgb(255, 255, 255)",
  );
  await expect(page.getByRole("alert")).toContainText(
    "We couldn’t load these tickets.",
  );
  await capture(page, "components", testInfo);
});

test("seller rows and navigation stay aligned and short pages anchor the footer", async ({
  page,
}, testInfo) => {
  if (testInfo.project.name === "desktop")
    await page.setViewportSize({ width: 2560, height: 1440 });
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready);
  const rows = page.locator(".featured-comparison .seller-option");
  const rowBox = () =>
    rows.first().evaluate((row) => {
      const r = row.getBoundingClientRect();
      return { x: r.x, y: r.y + scrollY, width: r.width, height: r.height };
    });
  const before = await rowBox();
  await rows
    .nth(1)
    .getByRole("radio", { name: /Seller B/ })
    .check();
  expect(await rowBox()).toEqual(before);
  await expect(rows.nth(1)).toHaveCSS("border-radius", "12px");
  await expect(rows.nth(1)).toHaveCSS("border-left-color", "rgb(35, 70, 234)");
  expect(
    await rows
      .nth(1)
      .evaluate((row) => parseFloat(getComputedStyle(row).paddingLeft)),
  ).toBeGreaterThanOrEqual(12);
  const navigation = page.getByRole("navigation", { name: "Main navigation" });
  await navigation.scrollIntoViewIfNeeded();
  const homeBox = await navigation.boundingBox();
  await page.getByRole("link", { name: /Saved/ }).click();
  const savedBox = await navigation.boundingBox();
  expect(Math.abs(homeBox.x - savedBox.x)).toBeLessThanOrEqual(1);
  expect(homeBox.y).toBe(savedBox.y);
  await expect
    .poll(() =>
      page
        .locator(".site-footer")
        .evaluate((footer) =>
          Math.abs(
            footer.getBoundingClientRect().bottom -
              Math.max(innerHeight, document.documentElement.scrollHeight),
          ),
        ),
    )
    .toBeLessThanOrEqual(1);
  await expect(page.locator("html")).toHaveCSS("scrollbar-gutter", "stable");
  await capture(page, "saved-layout", testInfo);
  await page.getByRole("link", { name: "Explore events", exact: true }).click();
  expect(
    Math.abs((await navigation.boundingBox()).x - homeBox.x),
  ).toBeLessThanOrEqual(1);
});
