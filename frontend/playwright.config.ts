import { defineConfig, devices } from "@playwright/test";

const PORT = process.env.PLAYWRIGHT_PORT ?? "3000";
const BASE_URL = process.env.PLAYWRIGHT_BASE_URL ?? `http://localhost:${PORT}`;

/**
 * Playwright starts the dev server itself when the port is free, and reuses
 * an already-running `pnpm dev` (Tab 1 in the stage RUN block) otherwise.
 * Set PLAYWRIGHT_PORT to avoid colliding with an unrelated dev server.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  // Navigation assertions (toHaveURL) get 10s: cold Turbopack first-compile
  // of a route under parallel workers can exceed the 5s default (B12).
  expect: { timeout: 10_000 },
  reporter: "line",
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `pnpm dev --port ${PORT}`,
    url: BASE_URL,
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
