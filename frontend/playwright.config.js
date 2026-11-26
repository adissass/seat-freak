import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.spec.js",
  fullyParallel: true,
  use: {
    baseURL: "http://127.0.0.1:4175",
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH }
      : {},
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "desktop",
      testIgnore: [
        "**/api.spec.js",
        "**/api-smoke.spec.js",
        "**/booking.spec.js",
        "**/admin.spec.js",
      ],
      use: { viewport: { width: 1440, height: 1000 } },
    },
    {
      name: "mobile",
      testIgnore: [
        "**/api.spec.js",
        "**/api-smoke.spec.js",
        "**/booking.spec.js",
        "**/admin.spec.js",
      ],
      use: {
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
    {
      name: "api-smoke",
      testMatch: "**/api-smoke.spec.js",
      use: {
        baseURL: "http://127.0.0.1:4176",
        viewport: { width: 1440, height: 1000 },
      },
    },
    {
      name: "api-desktop",
      testMatch: ["**/api.spec.js", "**/booking.spec.js", "**/admin.spec.js"],
      use: {
        baseURL: "http://127.0.0.1:4176",
        viewport: { width: 1440, height: 1000 },
      },
    },
    {
      name: "api-mobile",
      testMatch: ["**/api.spec.js", "**/booking.spec.js", "**/admin.spec.js"],
      use: {
        baseURL: "http://127.0.0.1:4176",
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: [
    {
      command: "npm run dev -- --host 127.0.0.1 --port 4175 --strictPort",
      url: "http://127.0.0.1:4175",
      reuseExistingServer: false,
      env: { VITE_DATA_MODE: "demo" },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 4176 --strictPort",
      url: "http://127.0.0.1:4176",
      reuseExistingServer: false,
      env: {
        VITE_DATA_MODE: "api",
        VITE_API_BASE_URL: process.env.SEATFREAK_SMOKE_API
          ? "http://api.seatfreak.test/api"
          : "http://127.0.0.1:8000/api",
      },
    },
  ],
});
