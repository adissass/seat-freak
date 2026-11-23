import { defineConfig } from "@playwright/test";

// Demo specs run against the default dev server. API specs (api-*.spec.js) run against a second server in
// API mode whose base URL is a placeholder host that every test intercepts, so no real backend is needed.
const demo = "http://127.0.0.1:4175";
const api = "http://127.0.0.1:4176";
const desktop = { viewport: { width: 1440, height: 1000 } };
const mobile = { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true };
const server = (port, env = "") => ({
  command: `${env} npm run dev -- --host 127.0.0.1 --port ${port} --strictPort`.trim(),
  url: `http://127.0.0.1:${port}`,
  reuseExistingServer: !process.env.CI,
});

export default defineConfig({
  testDir: "./tests",
  fullyParallel: true,
  use: {
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH }
      : {},
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", testIgnore: /api-.*\.spec\.js/, use: { ...desktop, baseURL: demo } },
    { name: "mobile", testIgnore: /api-.*\.spec\.js/, use: { ...mobile, baseURL: demo } },
    { name: "api-desktop", testMatch: /api-.*\.spec\.js/, use: { ...desktop, baseURL: api } },
    { name: "api-mobile", testMatch: /api-.*\.spec\.js/, use: { ...mobile, baseURL: api } },
  ],
  webServer: [
    server(4175, "VITE_DATA_MODE=demo"),
    server(4176, "VITE_DATA_MODE=api VITE_API_BASE_URL=http://api.seatfreak.test"),
    server(4177, "VITE_DATA_MODE=live"),
  ],
});
