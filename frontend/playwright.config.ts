import { defineConfig, devices } from "@playwright/test";

/**
 * Playwright starts the dev server itself when port 3000 is free, and reuses
 * an already-running `pnpm dev` (Tab 1 in the stage RUN block) otherwise.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  reporter: "line",
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "pnpm dev",
    url: "http://localhost:3000",
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
