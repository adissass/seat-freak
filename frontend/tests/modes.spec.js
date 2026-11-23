import { test, expect } from "@playwright/test";

test("demo mode stays offline: no requests leave the dev server", async ({ page, baseURL }) => {
  const outside = [];
  page.on("request", (request) => {
    if (!request.url().startsWith(baseURL) && !request.url().startsWith("data:")) outside.push(request.url());
  });
  await page.goto("/");
  await expect(page.getByText("Demo mode")).toBeVisible();
  await page.getByRole("link", { name: "Hollow Pines Live", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Hollow Pines Live" })).toBeVisible();
  await expect(page.locator(".event-facts")).toContainText("Fri, Nov 20, 2026 · 7:30 PM ET");
  expect(outside).toEqual([]);
});
