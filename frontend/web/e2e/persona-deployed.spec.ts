import type { Page } from "@playwright/test";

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
  const sockets: string[] = [];
  await page.routeWebSocket("**/ws", (socket) => {
    sockets.push(socket.protocols()[1] ?? "");
  });
  await signIn(page);
  await expect(signedInAs(page, "Dee Developer")).toBeVisible();
  await expect(devPanelButton(page)).toContainText("Myself");
  await openPanel(page);
  await expect(personaSection(page)).toContainText(
    "A real test user: the APIs enforce its access. Switching reloads this tab.",
  );
  await expectNoSeriousA11yViolations();
  const [own = ""] = tokensOf(claims.requests);
  claims.requests.length = 0;
  sockets.length = 0;
  const answer = service.hold();

  await personaSection(page).getByRole("button", { name: "Adjuster (TX)" }).click();
  await expect(page.getByText("Signing in as Adjuster (TX)…")).toBeVisible();
  await expect(devPanelButton(page)).toContainText("Adjuster (TX)");
  await expectNoSeriousA11yViolations();
  answer();

  await expect(signedInAs(page, "Adjuster (TX)")).toBeVisible();
  await expect(page).toHaveTitle("Adjuster (TX) · AIP-C01 Capstone");
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  await expect.poll(() => sockets.length).toBeGreaterThan(0);
  expect(service.requests).toHaveLength(1);
  expect(tokensOf(service.requests)).toEqual([own]);
  expect(service.requests[0]?.postDataJSON()).toEqual({ persona_id: "adjuster-tx" });
  const [token = ""] = service.issued;
  expect(new Set([...tokensOf(claims.requests), ...sockets])).toEqual(new Set([token]));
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

// A session as a Persona lasts as long as the developer's own, not one token's hour.
test("the Persona's token is renewed before it expires, and a failed renewal gets a second chance", async ({
  page,
}) => {
  await page.clock.install();
  await useFakeCognito(page, { user: "developer" });
  const claims = await serveFakeClaims(page);
  // Short, so that the developer's own token outlives all of them.
  const service = await servePersonaTokens(page, { lifetimeSeconds: 900 });
  await signIn(page);
  await choose(page, "Adjuster (FL)");
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();
  const [own = ""] = tokensOf(service.requests);

  await page.clock.fastForward("10:01");
  await expect.poll(() => service.issued.length).toBe(2);
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  claims.requests.length = 0;
  await page.getByRole("link", { name: "Portfolio" }).click();
  await page.getByRole("link", { name: "My Claims" }).click();
  await expect.poll(() => tokensOf(claims.requests)).toEqual([service.issued[1]]);

  // The renewal fails while the old token still works: nobody is disturbed.
  service.fail("Unavailable");
  await page.clock.fastForward("10:01");
  await expect.poll(() => service.requests.length).toBe(3);
  await page.getByRole("link", { name: "Portfolio" }).click();
  await page.getByRole("link", { name: "My Claims" }).click();
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  expect(new Set(tokensOf(claims.requests))).toEqual(new Set([service.issued[1]]));

  // Once it has expired there is no going on, least of all as the developer.
  await page.clock.fastForward("05:00");
  await page.getByRole("link", { name: "Portfolio" }).click();
  await page.getByRole("link", { name: "My Claims" }).click();
  await expect(
    page.getByRole("heading", { name: "Couldn't sign in as Adjuster (FL)" }),
  ).toBeVisible();
  await expect(devPanelButton(page)).toContainText("Adjuster (FL): failed");
  expect(new Set(tokensOf(service.requests))).toEqual(new Set([own]));
  expect(tokensOf(claims.requests)).not.toContain(own);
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
