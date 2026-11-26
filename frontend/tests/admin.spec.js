import { test, expect } from "@playwright/test";

async function setup(page, isAdmin = true) {
  const state = { requests: [], fail: false, empty: false };
  await page.addInitScript(() =>
    sessionStorage.setItem("seatfreak.accessToken", "admin-test"),
  );
  await page.route("http://127.0.0.1:8000/api/**", async (route) => {
    const request = route.request(),
      path = new URL(request.url()).pathname.slice(4);
    state.requests.push(path);
    const reply = (json, status = 200) => route.fulfill({ json, status });
    if (path === "/auth/me")
      return reply({
        id: 1,
        display_name: "Admin",
        email: "admin@example.com",
        is_admin: isAdmin,
      });
    if (path === "/watchlist") return reply([]);
    if (path === "/admin/booking/venues" && request.method() === "POST")
      return reply(
        {
          detail: {
            message:
              "Configuration conflicts with capacity, identity or screening constraints",
          },
        },
        409,
      );
    if (state.fail) return reply({ detail: "Admin access required" }, 403);
    const rows = path.endsWith("/reports")
      ? [
          {
            event_id: 7,
            completed_primary_orders: 2,
            completed_resale_orders: 1,
            primary_amount: "45.00",
            resale_amount: "30.00",
            failed_orders: 1,
            cancelled_orders: 1,
            pending_orders: 0,
          },
        ]
      : [];
    return reply({
      items: state.empty ? [] : rows,
      total: state.empty ? 0 : rows.length,
      limit: 20,
      offset: 0,
    });
  });
  return state;
}
test("non-admin cannot enter the workspace or make restricted requests", async ({
  page,
}) => {
  const state = await setup(page, false);
  await page.goto("/admin/booking");
  await expect(
    page.getByRole("heading", { name: "Admin access required." }),
  ).toBeVisible();
  expect(state.requests.some((p) => p.includes("/admin/"))).toBe(false);
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Admin", exact: true }),
  ).toHaveCount(0);
});
test("admin forms validate, surface conflicts, and reports handle dates/errors/empty states", async ({
  page,
}) => {
  const state = await setup(page);
  await page.goto("/admin/booking");
  await expect(page.getByText("No venue yet. Create one below.")).toBeVisible();
  await page.getByRole("button", { name: "Create venue", exact: true }).click();
  expect(state.requests.filter((p) => p.endsWith("/venues"))).toHaveLength(1);
  await page.getByLabel("Venue name", { exact: true }).fill("Test hall");
  await page.getByLabel("Street address").fill("1 Main");
  await page.getByLabel("City", { exact: true }).fill("Blacksburg");
  await page.getByLabel("Venue capacity").fill("4");
  await page.getByRole("button", { name: "Create venue", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Configuration conflicts",
  );
  await page.getByRole("button", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("table")).toContainText("2 / $45.00");
  await expect(page.getByRole("table")).toContainText("1 / $30.00");
  await page.getByLabel("From date (UTC)", { exact: true }).fill("2027-05-01");
  await page.getByLabel("Until date (UTC, excluded)").fill("2027-04-01");
  await page.getByRole("button", { name: "Run report", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Until date must be after From date",
  );
  state.fail = true;
  await page.getByLabel("Until date (UTC, excluded)").fill("2027-06-01");
  await page.getByRole("button", { name: "Run report", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Admin access required");
  state.fail = false;
  state.empty = true;
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(
    page.getByText("No booking orders in this date range."),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});
