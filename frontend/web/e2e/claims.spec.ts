import type { Page, Request } from "@playwright/test";

import { serveFakeClaims } from "./fake-claims-server";
import { useFakeCognito } from "./fake-cognito";
import { expect, test } from "./fixtures";

async function openByForm(page: Page): Promise<void> {
  await page.getByRole("button", { name: "New Claim" }).click();
  const dialog = page.getByRole("dialog", { name: "New Claim" });
  await dialog.getByLabel("Policy number").fill("FL12345678");
  await dialog.getByLabel("Date of loss").fill("2026-04-30");
  await dialog.getByLabel("Region").selectOption("Florida");
  await dialog.getByRole("button", { name: "Open Claim" }).click();
}

async function signIn(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Continue" }).click();
}

// Demo mode: the production build, served with the production CSP and the local
// config.json, starts signed in and shows the fake api's claims. The fixture
// fails the test on any CSP violation; `expectNoSeriousA11yViolations` runs axe.
test("an adjuster sees My Claims on the start page", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
  await expect(page.getByRole("row", { name: /Demo Policyholder/u })).toBeVisible();
  await expectNoSeriousA11yViolations();
});

// The dialog is modal on the browser's own terms, so the keyboard has to work:
// focus goes in, Escape closes it, and focus returns to the button.
test("an adjuster opens a Claim by form, with the keyboard at hand", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.goto("/");
  const newClaim = page.getByRole("button", { name: "New Claim" });
  const dialog = page.getByRole("dialog", { name: "New Claim" });
  await newClaim.click();
  await expect(dialog).toBeVisible();
  await expectNoSeriousA11yViolations();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(newClaim).toBeFocused();

  await newClaim.click();
  await dialog.getByRole("button", { name: "Open Claim" }).click();
  await expect(dialog.getByLabel("Policy number")).toBeFocused();
  await expectNoSeriousA11yViolations();
  await page.keyboard.press("Escape");

  await openByForm(page);

  await expect(dialog).toBeHidden();
  await expect(page.getByRole("row", { name: /CLM-\d{4}-000002/u })).toContainText("Opened");
  await expectNoSeriousA11yViolations();
});

// The same journey through the real API code: the production bundle, the
// generated schemas and the CSP's connect-src, against a server at the edge.
test("a deployed site opens the Claim through the API as the signed-in user", async ({ page }) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page);
  await signIn(page);
  await expect(page.getByText("You have no claims yet.")).toBeVisible();

  await openByForm(page);

  await expect(page.getByRole("row", { name: /CLM-2026-000001/u })).toBeVisible();
  const posts = server.requests.filter((r: Request) => r.method() === "POST");
  expect(posts).toHaveLength(1);
  expect(posts[0]?.headers()["idempotency-key"]).toMatch(/^[\da-f-]{36}$/u);
  for (const request of server.requests) {
    // A JWT: three dot-separated parts.
    expect(request.headers()["authorization"]?.split(".")).toHaveLength(3);
  }
});

// An admin or analyst can sign in, but My Claims isn't theirs.
test("a user without the adjuster role is told so", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page);
  await serveFakeClaims(page, { isForbidden: true });
  await signIn(page);

  await expect(page.getByRole("alert")).toContainText("Only Adjusters");
  await expectNoSeriousA11yViolations();
});
