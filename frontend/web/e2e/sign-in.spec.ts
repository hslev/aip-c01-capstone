import { createHash } from "node:crypto";

import type { Page } from "@playwright/test";

import { serveFakeClaims } from "./fake-claims-server";
import { useFakeCognito } from "./fake-cognito";
import { expect, test } from "./fixtures";

// Signing in to the deployed site: the real sign-in code, in the production
// build under the production CSP, against a fake Cognito.

async function signIn(page: Page): Promise<void> {
  await serveFakeClaims(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
}

// PKCE is what stops a stolen code from being exchanged, so the check is that
// the token request proves knowledge of the challenge, not only that it's sent.
test("an adjuster signs in with an authorization code and PKCE", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  const cognito = await useFakeCognito(page);
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await expectNoSeriousA11yViolations();

  await signIn(page);

  await expect(page.getByText("Ada Adjuster")).toBeVisible();
  await expect(page.getByText("You have no claims yet.")).toBeVisible();
  await expectNoSeriousA11yViolations();
  // The one-time code must not stay in the address bar or the history.
  expect(new URL(page.url()).search).toBe("");

  expect(cognito.authorizeRequests).toHaveLength(1);
  expect(cognito.tokenRequests).toHaveLength(1);
  const authorize = cognito.authorizeRequests[0]?.searchParams;
  const token = cognito.tokenRequests[0];
  expect(authorize?.get("response_type")).toBe("code");
  expect(authorize?.get("code_challenge_method")).toBe("S256");
  expect(token?.get("grant_type")).toBe("authorization_code");
  const verifier = token?.get("code_verifier") ?? "";
  expect(authorize?.get("code_challenge")).toBe(
    createHash("sha256").update(verifier).digest("base64url"),
  );
});

// Tokens live in Secure, SameSite=Strict cookies, so a reload keeps the session
// and nothing token-like is left in localStorage.
test("a session survives a reload, in cookies only", async ({ page, context }) => {
  await useFakeCognito(page);
  await signIn(page);

  await page.reload();
  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();

  const cookies = await context.cookies();
  expect(cookies.map((c) => c.name.split(".").at(-1))).toContain("idToken");
  for (const cookie of cookies) {
    expect(cookie, cookie.name).toMatchObject({ secure: true, sameSite: "Strict" });
  }
  const stored = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]));
  expect(stored).not.toMatch(/token/iu);
});

// Signing out ends the session at Cognito too (refresh token revoked, managed
// login cookie cleared by /logout), so the next person gets a login form.
test("an adjuster signs out", async ({ page, context }) => {
  const cognito = await useFakeCognito(page);
  await signIn(page);

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Signed out" })).toBeVisible();
  await page.getByRole("link", { name: "Continue" }).click();

  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  expect(cognito.revokeRequests).toHaveLength(1);
  expect(await context.cookies()).toEqual([]);
});

// A bookmarked route opens directly for a signed-in user.
test("a deep link opens its page within the session", async ({ page }) => {
  await useFakeCognito(page);
  await signIn(page);

  await page.goto("/portfolio");

  await expect(page.getByRole("heading", { name: "Portfolio" })).toBeVisible();
});

// Somebody sends a link to a Claim, and the colleague's session ended overnight.
test("a deep link opens its page after signing in", async ({ page }) => {
  await useFakeCognito(page);
  await serveFakeClaims(page);
  await page.goto("/portfolio?from=mail");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Continue" }).click();

  await expect(page.getByRole("heading", { name: "Portfolio" })).toBeVisible();
  const { pathname, search } = new URL(page.url());
  expect(pathname + search).toBe("/portfolio?from=mail");
  expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
});
