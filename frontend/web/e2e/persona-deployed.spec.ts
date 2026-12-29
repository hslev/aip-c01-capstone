import type { Page, Request } from "@playwright/test";

import { signIn } from "./claims-steps";
import { serveFakeClaims } from "./fake-claims-server";
import { useFakeCognito } from "./fake-cognito";
import { servePersonaTokens } from "./fake-persona-tokens";
import { expect, test } from "./fixtures";
import {
  choose,
  devPanelButton,
  openPanel,
  personaSection,
  signedInAs,
  stored,
} from "./persona-steps";

// Switching Persona on the deployed site: the real sign-in and HTTP code, against a fake
// Cognito, a fake token service and a fake Claims API.

function tokensOf(requests: readonly { headers: () => Record<string, string> }[]): string[] {
  return requests.map((request) => request.headers()["authorization"] ?? "");
}

// Waits until the page has the answer to the last of `count` requests. One that has only
// been sent says nothing yet about what the page will do next.
async function answered(requests: readonly Request[], count: number): Promise<void> {
  await expect.poll(() => requests.length).toBe(count);
  const response = await requests.at(-1)?.response();
  await response?.finished();
}

// When its socket opens, the page asks for the Claims again. At a moment of its own, that
// would end up among the requests that a journey counts, so each socket waits for `open`.
async function holdSockets(page: Page, claims: { readonly requests: readonly Request[] }) {
  // By the token that the page sent.
  const held = new Map<string, () => void>();
  await page.routeWebSocket("**/ws", (socket) => {
    const { promise, resolve } = Promise.withResolvers<void>();
    held.set(socket.protocols()[1] ?? "", resolve);
    return promise;
  });
  return {
    tokens: () => [...held.keys()],
    // Returns once the page has its Claims again and asks for nothing more by itself.
    open: async (token: string): Promise<void> => {
      await expect(page.getByText("You have no claims yet.")).toBeVisible();
      await expect.poll(() => held.has(token)).toBe(true);
      const before = claims.requests.length;
      held.get(token)?.();
      await answered(claims.requests, before + 1);
    },
  };
}

// Every token that a page could have left behind.
async function storedTokens(page: Page): Promise<string> {
  const storages = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]));
  return storages + JSON.stringify(await page.context().cookies());
}

// The main path: the APIs see the Persona's own user, and nothing of it stays behind.
test("a developer becomes a Persona, whose token every API gets, and goes back", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page, { user: "developer" });
  const claims = await serveFakeClaims(page);
  const service = await servePersonaTokens(page);
  const sockets = await holdSockets(page, claims);
  await signIn(page);
  await expect(signedInAs(page, "Dee Developer")).toBeVisible();
  await expect(devPanelButton(page)).toContainText("Myself");
  await openPanel(page);
  await expect(personaSection(page)).toContainText(
    "A real test user: the APIs enforce its access. Switching reloads this tab.",
  );
  await expectNoSeriousA11yViolations();
  await expect.poll(() => claims.requests.length).toBeGreaterThan(0);
  const [own = ""] = tokensOf(claims.requests);
  await sockets.open(own);
  claims.requests.length = 0;
  const answer = service.hold();

  await personaSection(page).getByRole("button", { name: "Adjuster (TX)" }).click();
  await expect(page.getByText("Signing in as Adjuster (TX)…")).toBeVisible();
  await expect(devPanelButton(page)).toContainText("Adjuster (TX)");
  await expectNoSeriousA11yViolations();
  answer();

  await expect(signedInAs(page, "Adjuster (TX)")).toBeVisible();
  await expect(page).toHaveTitle("Adjuster (TX) · AIP-C01 Capstone");
  await sockets.open(service.issued[0] ?? "");
  expect(service.requests).toHaveLength(1);
  expect(tokensOf(service.requests)).toEqual([own]);
  expect(service.requests[0]?.postDataJSON()).toEqual({ persona_id: "adjuster-tx" });
  const [token = ""] = service.issued;
  expect(new Set(tokensOf(claims.requests))).toEqual(new Set([token]));
  expect(sockets.tokens()).toEqual([own, token]);
  expect(await stored(page)).toEqual({ persona: "adjuster-tx" });
  expect(await storedTokens(page)).not.toContain(token);

  await choose(page, "Myself (Dee Developer)");
  await expect(signedInAs(page, "Dee Developer")).toBeVisible();
  await expect(page).toHaveTitle("AIP-C01 Capstone");
  expect(await stored(page)).toEqual({});
  expect(service.requests).toHaveLength(1);
});

// Nobody should work as the wrong person because a service was down.
test("a failed switch says so, and Try again finishes it", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page, { user: "developer" });
  const claims = await serveFakeClaims(page);
  const service = await servePersonaTokens(page);
  await signIn(page);
  await expect(signedInAs(page, "Dee Developer")).toBeVisible();
  // The developer's own requests are over.
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  claims.requests.length = 0;
  service.fail("UpstreamFailed");

  await choose(page, "Adjuster (TX)");

  await expect(
    page.getByRole("heading", { name: "Couldn't sign in as Adjuster (TX)" }),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText("This Persona's test user can't sign in.");
  await expect(page.getByText("mise run //infra:users:personas")).toBeVisible();
  await expect(devPanelButton(page)).toContainText("Adjuster (TX): failed");
  await expect(page).toHaveTitle("Adjuster (TX) · AIP-C01 Capstone");
  await expectNoSeriousA11yViolations();
  // Only Try again asks again.
  expect(service.requests).toHaveLength(1);
  expect(claims.requests).toHaveLength(0);

  service.fail(null);
  await page.getByRole("button", { name: "Try again" }).click();

  await expect(signedInAs(page, "Adjuster (TX)")).toBeVisible();
  await expect(devPanelButton(page)).toHaveText(/Adjuster \(TX\)$/u);
  await expect.poll(() => claims.requests.length).toBeGreaterThan(0);
  expect(new Set(tokensOf(claims.requests))).toEqual(new Set(service.issued));
});

test("after a failed switch, Back to myself needs no token service", async ({ page }) => {
  await useFakeCognito(page, { user: "developer", hasDevTools: false });
  await serveFakeClaims(page);
  await signIn(page);

  await choose(page, "Analyst");
  await expect(page.getByRole("heading", { name: "Couldn't sign in as Analyst" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("config.json has no devToolsUrl");

  await page.getByRole("button", { name: "Back to myself" }).click();
  await expect(signedInAs(page, "Dee Developer")).toBeVisible();
  expect(await stored(page)).toEqual({});
});

// A developer becomes "Adjuster (FL)", whose tokens last 15 minutes and are renewed after 10.
// So short that the developer's own token outlives all of them.
async function becomeForMinutes(page: Page) {
  await page.clock.install();
  const claims = await serveFakeClaims(page);
  // A connection that holds, so that nothing but a click asks for a token.
  const sockets = await holdSockets(page, claims);
  const service = await servePersonaTokens(page, { lifetimeSeconds: 900 });
  await signIn(page);
  await choose(page, "Adjuster (FL)");
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();
  await sockets.open(service.issued[0] ?? "");
  const [own = ""] = tokensOf(service.requests);
  claims.requests.length = 0;
  return { claims, service, own };
}

async function askForClaims(page: Page): Promise<void> {
  await page.getByRole("link", { name: "Portfolio" }).click();
  await page.getByRole("link", { name: "My Claims" }).click();
}

function couldNotSignIn(page: Page) {
  return page.getByRole("heading", { name: "Couldn't sign in as Adjuster (FL)" });
}

// A session as a Persona lasts as long as the developer's own, not one token's hour.
test("the Persona's token is renewed before it expires, and a failed renewal is tried until it works", async ({
  page,
}) => {
  await useFakeCognito(page, { user: "developer" });
  const { claims, service, own } = await becomeForMinutes(page);
  const latest = (): string | undefined => tokensOf(claims.requests).at(-1);

  await page.clock.fastForward("10:01");
  await answered(service.requests, 2);
  await askForClaims(page);
  await expect.poll(latest).toBe(service.issued[1]);

  // The renewal fails while the old token still works: nobody is disturbed.
  service.fail("Unavailable");
  await page.clock.fastForward("10:01");
  await answered(service.requests, 3);
  await page.clock.fastForward("00:31");
  await answered(service.requests, 4);
  claims.requests.length = 0;
  await askForClaims(page);
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  await expect.poll(latest).toBe(service.issued[1]);

  // It is back before the old token expires, and nobody had to do anything.
  service.fail(null);
  await page.clock.fastForward("00:31");
  await answered(service.requests, 5);
  await page.clock.fastForward("05:00");
  await askForClaims(page);
  await expect.poll(latest).toBe(service.issued[2]);
  expect(new Set(tokensOf(claims.requests))).toEqual(new Set(service.issued.slice(1)));
  expect(new Set(tokensOf(service.requests))).toEqual(new Set([own]));
});

// A laptop wakes up before its network does. The failure page would cost what was typed.
test("a token service that is away for a moment after the token expired disturbs nobody", async ({
  page,
}) => {
  await useFakeCognito(page, { user: "developer" });
  const { claims, service, own } = await becomeForMinutes(page);
  service.fail("Unavailable");
  await page.clock.fastForward("16:00");

  await askForClaims(page);
  // The first request, the renewal on waking up, and the click's.
  await expect.poll(() => service.requests.length).toBeGreaterThan(2);
  await expect(couldNotSignIn(page)).toBeHidden();
  expect(tokensOf(claims.requests)).toEqual([]);
  service.fail(null);

  await expect.poll(() => claims.requests.length).toBeGreaterThan(0);
  expect(new Set(tokensOf(claims.requests))).toEqual(new Set([service.issued[1]]));
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();
  expect(new Set(tokensOf(service.requests))).toEqual(new Set([own]));
});

// Nobody should look at "Signing in as…" for minutes.
test("a token service that hangs isn't asked again", async ({ page }) => {
  await page.clock.install();
  await useFakeCognito(page, { user: "developer" });
  await serveFakeClaims(page);
  const service = await servePersonaTokens(page);
  await signIn(page);
  await expect(signedInAs(page, "Dee Developer")).toBeVisible();
  const answer = service.hold();
  await choose(page, "Adjuster (FL)");
  await expect.poll(() => service.requests.length).toBe(1);
  service.fail("Unavailable");

  await page.clock.fastForward("00:30");
  answer();

  await expect(couldNotSignIn(page)).toBeVisible();
  expect(service.requests).toHaveLength(1);
});

// Without a token there is no going on, least of all as the developer.
test("a token service that stays away after the token expired ends in the failure page", async ({
  page,
}) => {
  await useFakeCognito(page, { user: "developer" });
  const { claims, service, own } = await becomeForMinutes(page);
  service.fail("Unavailable");
  await page.clock.fastForward("16:00");

  await askForClaims(page);

  await expect(couldNotSignIn(page)).toBeVisible({ timeout: 15_000 });
  await expect(devPanelButton(page)).toContainText("Adjuster (FL): failed");
  // A few tries, and then only Try again asks again.
  const tries = service.requests.length;
  expect(tries).toBeLessThanOrEqual(6);
  await page.clock.fastForward("02:00");
  await expect(couldNotSignIn(page)).toBeVisible();
  expect(service.requests).toHaveLength(tries);
  expect(new Set(tokensOf(service.requests))).toEqual(new Set([own]));
  expect(tokensOf(claims.requests)).toEqual([]);
});

// Waiting can't repair a test user, so the developer learns at once what does.
test("a broken test user is reported at once when the token has expired", async ({ page }) => {
  await useFakeCognito(page, { user: "developer" });
  const { claims, service } = await becomeForMinutes(page);
  service.fail("UpstreamFailed");
  await page.clock.fastForward("16:00");

  await askForClaims(page);

  await expect(couldNotSignIn(page)).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText("This Persona's test user can't sign in.");
  // The first request, the renewal on waking up, and the click's.
  expect(service.requests.length).toBeLessThanOrEqual(3);
  expect(tokensOf(claims.requests)).toEqual([]);
});

// A refresh keeps the Persona, but never its token.
test("a reload asks for a new token", async ({ page }) => {
  await useFakeCognito(page, { user: "developer" });
  await serveFakeClaims(page);
  const service = await servePersonaTokens(page);
  await signIn(page);
  await choose(page, "Adjuster (FL)");
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();

  await page.reload();

  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();
  expect(service.issued).toHaveLength(2);
});

// The day after: the developer carries on where they were.
test("when the developer's own sign-in has run out, signing in leads back to the Persona", async ({
  page,
  context,
}) => {
  await page.clock.install();
  await useFakeCognito(page, { user: "developer" });
  await serveFakeClaims(page);
  const service = await servePersonaTokens(page, { lifetimeSeconds: 900 });
  await signIn(page);
  await page.getByRole("link", { name: "Portfolio" }).click();
  await choose(page, "Adjuster (TX)");
  await expect(signedInAs(page, "Adjuster (TX)")).toBeVisible();

  // Without a reload: the page finds out when it needs the next token.
  await context.clearCookies();
  await page.clock.fastForward("16:00");
  await page.getByRole("link", { name: "My Claims" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  // Nobody is signed in, so nobody is a Persona yet.
  await expect(devPanelButton(page)).toContainText(/v\d+\.\d+\.\d+$/u);
  await expect(page).toHaveTitle("AIP-C01 Capstone");
  expect(service.issued).toHaveLength(1);

  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Continue" }).click();

  await expect(signedInAs(page, "Adjuster (TX)")).toBeVisible();
  expect(await stored(page)).toEqual({ persona: "adjuster-tx" });
  expect(service.issued).toHaveLength(2);
});

// Whoever signs in next on this machine must not become a Persona.
test("signing out as a Persona ends the developer's own sign-in and forgets the Persona", async ({
  page,
  context,
}) => {
  const cognito = await useFakeCognito(page, { user: "developer" });
  await serveFakeClaims(page);
  const service = await servePersonaTokens(page);
  await signIn(page);
  await choose(page, "Adjuster (FL)");
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Signed out" })).toBeVisible();
  await page.getByRole("link", { name: "Continue" }).click();

  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  expect(cognito.revokeRequests).toHaveLength(1);
  expect(await context.cookies()).toEqual([]);
  expect(await stored(page)).toEqual({});
  await signIn(page);
  await expect(signedInAs(page, "Dee Developer")).toBeVisible();
  expect(service.requests).toHaveLength(1);
});

// Most testers are staff. A stored id, from a developer before them, changes nothing.
test("somebody without a developer login stays who they are and learns how to get one", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page, { user: "adjuster" });
  const claims = await serveFakeClaims(page);
  const service = await servePersonaTokens(page);
  await page.addInitScript(() => {
    sessionStorage.setItem("persona", "adjuster-tx");
  });
  await signIn(page);

  await expect(signedInAs(page, "Ada Adjuster")).toBeVisible();
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  await expect(page).toHaveTitle("AIP-C01 Capstone");
  await expect(devPanelButton(page)).toContainText(/v\d+\.\d+\.\d+$/u);
  await openPanel(page);
  await expect(personaSection(page)).toContainText("mise run //infra:users:create");
  await expect(personaSection(page).getByRole("button")).toHaveCount(0);
  await expectNoSeriousA11yViolations();
  expect(claims.requests.length).toBeGreaterThan(0);
  expect(service.requests).toHaveLength(0);
});
