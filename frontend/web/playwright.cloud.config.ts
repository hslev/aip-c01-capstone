import { defineConfig, devices } from "@playwright/test";

// The deployed site (`mise run :test:cloud`), unlike playwright.config.ts, which
// serves the build itself.
export default defineConfig({
  testDir: "e2e-cloud",
  forbidOnly: true,
  retries: 0,
  // Aurora may have to wake, and the sign-in pages are Cognito's own.
  timeout: 120_000,
  reporter: "list",
  // No trace, video or screenshot: a trace would hold the password and the tokens.
  use: { baseURL: process.env["E2E_SITE_URL"] ?? "", trace: "off" },
  outputDir: "test-results/cloud",
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
