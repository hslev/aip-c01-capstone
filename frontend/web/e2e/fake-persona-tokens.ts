import type { Page, Request } from "@playwright/test";

import { fakeJwt } from "./fake-cognito";

// The Persona token service at the network edge. Its answers follow
// backend/tooling/persona-tokens, whose own tests cover whom it refuses.

const PROBLEMS = {
  Unavailable: 503,
  UpstreamFailed: 502,
} as const;

export type FakePersonaTokens = {
  readonly requests: Request[];
  // What it handed out, in order.
  readonly issued: string[];
  // From now on it answers with this problem, or works again.
  fail: (problem: keyof typeof PROBLEMS | null) => void;
  // Holds back every answer until the function it returns is called.
  hold: () => () => void;
};

// Call it before a Persona is chosen.
export async function servePersonaTokens(
  page: Page,
  { lifetimeSeconds = 3600 }: { lifetimeSeconds?: number } = {},
): Promise<FakePersonaTokens> {
  let problem: keyof typeof PROBLEMS | null = null;
  let held: Promise<void> = Promise.resolve();
  const seen: FakePersonaTokens = {
    requests: [],
    issued: [],
    fail: (next) => {
      problem = next;
    },
    hold: () => {
      const { promise, resolve } = Promise.withResolvers<void>();
      held = promise;
      return resolve;
    },
  };
  await page.route("**/dev-tools/persona-token", async (route) => {
    seen.requests.push(route.request());
    await held;
    if (problem !== null) {
      const status = PROBLEMS[problem];
      await route.fulfill({
        status,
        contentType: "application/problem+json",
        body: JSON.stringify({ type: problem, title: problem, status, detail: "", errors: [] }),
      });
      return;
    }
    // The page's clock, which a journey may have moved.
    const expiresAt = new Date((await page.evaluate(() => Date.now())) + lifetimeSeconds * 1000);
    const token = fakeJwt({ jti: `persona-token-${seen.issued.length + 1}` });
    seen.issued.push(token);
    await route.fulfill({
      headers: { "cache-control": "no-store" },
      json: { id_token: token, expires_at: expiresAt.toISOString() },
    });
  });
  return seen;
}
