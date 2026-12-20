import { createServer } from "node:net";

import { defineConfig, devices } from "@playwright/test";

// A free port, picked once in the runner process and inherited by workers
// through the environment: `check` may run a planted-violation copy of this
// suite at the same time, so a fixed port would collide.
async function freePort(): Promise<string> {
  const server = createServer();
  await new Promise<void>((resolve) => {
    server.listen(0, "127.0.0.1", resolve);
  });
  const address = server.address();
  await new Promise((resolve) => server.close(resolve));
  if (address === null || typeof address === "string") {
    throw new Error("could not pick a free port");
  }
  return String(address.port);
}

process.env["E2E_PORT"] ??= await freePort();
const port = process.env["E2E_PORT"];

export default defineConfig({
  testDir: "e2e",
  forbidOnly: true,
  // No automatic retries: a flaky journey gets fixed (CODING_STANDARDS.md `no-automatic-retries`).
  retries: 0,
  reporter: "list",
  use: { baseURL: `http://127.0.0.1:${port}`, trace: "retain-on-failure" },
  outputDir: "test-results",
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // The production build (`mise run :build` runs first) under `vite preview`,
  // which sends the production CSP header and serves dev/config.json.
  webServer: {
    command: `bunx --no-install vite preview --host 127.0.0.1 --port ${port} --strictPort`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
  },
});
