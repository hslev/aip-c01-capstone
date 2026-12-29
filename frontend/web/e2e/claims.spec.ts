import type { Page, Request } from "@playwright/test";

import { openDemo, openUploadTab, PROOF_OF_LOSS, signIn } from "./claims-steps";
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

// Demo mode: the production build, served with the production CSP and the local
// config.json, starts signed in and shows the Persona's sample Claims. The fixture
// fails the test on any CSP violation; `expectNoSeriousA11yViolations` runs axe.
test("an adjuster sees My Claims on the start page", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await openDemo(page);

  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
  await expect(page.getByRole("row", { name: /Marisol Vance/u })).toBeVisible();
  await expectNoSeriousA11yViolations();
});

// A row's link is stretched over its row. In Safari it once covered the whole page: every
// click opened a Claim, also the one on Sign out.
test("only a click on its row opens a Claim", async ({ page }) => {
  await openDemo(page);
  const row = page.getByRole("row", { name: /Marisol Vance/u });
  await expect(row).toBeVisible();

  await page.getByRole("heading", { name: "My Claims" }).click();
  await page.mouse.click(5, 500);
  await expect(row).toBeVisible();

  // By position: Playwright's own click refuses a cell that the link covers.
  const state = await row.getByRole("cell").last().boundingBox();
  await page.mouse.click((state?.x ?? 0) + (state?.width ?? 0) - 10, (state?.y ?? 0) + 10);
  await expect(page).toHaveURL(/open=/u);
});

// The dialog is modal on the browser's own terms, so the keyboard has to work:
// focus goes in, Escape closes it, and focus returns to the button.
test("an adjuster opens a Claim by form, with the keyboard at hand", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await openDemo(page);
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
  await expect(page.getByRole("row", { name: /CLM-\d{4}-000004/u })).toContainText("Opened");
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

// The slice's main path, from the file to the Claim's own page. Back has to lead
// to the list, because the open Claim is part of the address.
test("an adjuster uploads a Proof of Loss and reads its fields", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await openDemo(page);
  await openUploadTab(page);
  await expectNoSeriousA11yViolations();

  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);

  await expect(page.getByText("Extracting…")).toBeVisible();
  await expect(page.getByRole("heading", { name: /^CLM-\d{4}-000004$/u })).toBeVisible();
  await expect(page).toHaveURL(/\?open=/u);
  await expect(page.getByLabel("Email", { exact: true })).toHaveValue("marisol.vance@example.com");
  await expectNoSeriousA11yViolations();
  await page.reload();
  // Demo mode forgets its Claims, which makes this a link to an unknown one.
  await expect(page.getByRole("alert")).toContainText("isn't yours");
  await page.goBack();
  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
});

// The browser sends the file straight to the bucket: past the API, under the CSP
// of the production build, and without the user's token.
test("a deployed site sends the document to storage under its grant", async ({ page }) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page);
  await signIn(page);
  await openUploadTab(page);

  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);

  await expect(page.getByLabel("Policyholder", { exact: true })).toHaveValue("Pat Holder");
  expect(server.uploads).toHaveLength(1);
  expect(server.uploads[0]).toMatch(/name="policy"[\s\S]+name="file"[\s\S]+%PDF-1\.7/u);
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
