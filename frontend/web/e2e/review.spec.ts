import type { Page } from "@playwright/test";

import { openDemo, openUploadTab, PROOF_OF_LOSS, signIn } from "./claims-steps";
import { serveFakeClaims } from "./fake-claims-server";
import { useFakeCognito } from "./fake-cognito";
import { expect, test } from "./fixtures";

// How much of the picture is print. A canvas that stayed empty has none.
async function darkPixels(page: Page): Promise<number> {
  return page.locator("canvas").evaluate((canvas) => {
    if (!(canvas instanceof HTMLCanvasElement) || canvas.width === 0) {
      return 0;
    }
    const context = canvas.getContext("2d");
    const data = context?.getImageData(0, 0, canvas.width, canvas.height).data ?? [];
    let dark = 0;
    for (let at = 0; at < data.length; at += 4) {
      const isDark = (data[at] ?? 255) < 100 && (data[at + 1] ?? 255) < 100;
      dark += isDark && (data[at + 3] ?? 0) > 0 ? 1 : 0;
    }
    return dark;
  });
}

// Through the real API code and pdf.js on the production bundle: its worker, its
// fonts and its canvas all have to get past the CSP. The token stays with the API.
test("a deployed site shows a field in the PDF, and sends the Review", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page);
  await signIn(page);
  await openUploadTab(page);
  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);

  await page.getByRole("button", { name: "Policyholder", exact: true }).click();

  await expect(page.getByRole("figure", { name: /Policyholder/u })).toBeVisible();
  await expect.poll(() => darkPixels(page)).toBeGreaterThan(200);
  expect(server.downloads).toHaveLength(1);
  expect(server.downloads[0]?.headers()["authorization"]).toBeUndefined();
  await expectNoSeriousA11yViolations();

  await page.getByRole("button", { name: /unflagged/u }).click();
  await page.getByLabel("Policyholder", { exact: true }).fill("Pat Q. Holder");
  await page.getByRole("button", { name: "Submit review" }).click();

  await expect(page.getByText("Reviewed", { exact: true }).first()).toBeVisible();
  expect(server.reviews).toHaveLength(1);
  expect(server.reviews[0]).toHaveProperty(["fields", "policyholder_name"], {
    decision: "correct",
    value: "Pat Q. Holder",
  });
});

// The wire's names, the checkbox and the dialog, against the real API code: a Likely
// Duplicate holds the Review back until it is ticked.
test("a deployed site has a Likely Duplicate acknowledged before the Review is sent", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page, {
    likelyDuplicate: { claim_number: "CLM-2026-000003", opener: "Robin Reyes" },
  });
  await signIn(page);
  await openUploadTab(page);
  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);

  await expect(page.getByText(/CLM-2026-000003, opened by Robin Reyes/u)).toBeVisible();
  const submit = page.getByRole("button", { name: "Submit review" });
  await expect(submit).toBeDisabled();
  await expectNoSeriousA11yViolations();
  await page.getByRole("checkbox", { name: /isn't a duplicate/u }).press("Space");
  await submit.click();

  await expect(page.getByText("Reviewed", { exact: true }).first()).toBeVisible();
  expect(server.reviews[0]).toHaveProperty("duplicate_acknowledged", true);
});

test("a deployed site replaces a document, and reviews the new one", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page);
  await signIn(page);
  await openUploadTab(page);
  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);

  await page.getByRole("button", { name: "Replace the Proof of Loss" }).press("Enter");
  const dialog = page.getByRole("dialog", { name: "Replace the Proof of Loss" });
  await expect(dialog.getByText(/is lost/u)).toBeVisible();
  await expectNoSeriousA11yViolations();
  await dialog.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);
  await expect(dialog).toBeHidden();
  await page.getByRole("button", { name: "Submit review" }).click();

  await expect(page.getByText("Reviewed", { exact: true }).first()).toBeVisible();
  expect(server.uploads).toHaveLength(2);
  const attached = server.requests.find((request) => request.url().endsWith("/proof-of-loss"));
  expect(attached?.headers()["idempotency-key"]).toMatch(/.{16,}/u);
  expect(server.reviews[0]).toHaveProperty("upload_id", "0197a3b0-0000-7000-8000-000000000003");
});

// Decides what is left of the fake's made-up document with the keyboard alone, and
// submits it. The focus is on the Claim's heading, as whoever opens one finds it.
async function reviewByKeyboard(page: Page): Promise<void> {
  await page.getByRole("button", { name: /^Accept \d+ unflagged$/u }).press("Enter");
  await page.getByRole("button", { name: "Accept Phone" }).press("Enter");
  await page.getByRole("button", { name: "Accept Email" }).press("Enter");
  await page.getByRole("textbox", { name: "Contents: amount claimed" }).fill("$12,480.00");
  await page.getByRole("button", { name: "Submit review" }).press("Enter");
}

// Two Claims await a Review: the first leads to the second, the second to the list.
test("an adjuster reviews one Claim after the other with the keyboard", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.clock.install();
  await openDemo(page);
  await openUploadTab(page);
  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);
  const uploaded = page.getByRole("heading", { name: /^CLM-\d{4}-000004$/u });
  await expect(uploaded).toBeFocused();
  await expect(page.getByText("1 of 2 awaiting review")).toBeVisible();

  await page.getByRole("button", { name: "Submit review" }).press("Enter");
  await expect(page.getByText("21 fields need another look.")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Policy number" })).toBeFocused();
  await expectNoSeriousA11yViolations();
  await reviewByKeyboard(page);

  await expect(page.getByRole("heading", { name: "CLM-2026-000001" })).toBeFocused();
  const message = page.getByText(/000004 is now Reviewed\. This is the next Claim\./u);
  await expect(message).toBeVisible();
  await expectNoSeriousA11yViolations();
  // It stays for 8 s. The scan above takes seconds of them on a slow machine.
  await page.clock.fastForward(3000);
  await expect(message).toBeVisible();
  await page.clock.fastForward(5000);
  await expect(message).toBeHidden();
  await reviewByKeyboard(page);

  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
  const row = page.getByRole("row", { name: /CLM-2026-000001/u });
  await expect(row).toContainText("Just now, by you");
  await expect(row.getByRole("link")).toBeFocused();
  await expectNoSeriousA11yViolations();
});

// The open Claim is part of the address, and the unsubmitted Review part of neither.
test("Back, Forward and a saved link lead to the Claim, and closing the tab asks first", async ({
  page,
}) => {
  await openDemo(page);
  // Anywhere on the row, not only on the number: the link lies over all of it, which is
  // why Playwright wouldn't click the cell itself.
  await page.getByRole("cell", { name: "Marisol Vance" }).click({ force: true });
  const claim = page.getByRole("heading", { name: "CLM-2026-000001" });
  await expect(claim).toBeFocused();
  await page.getByRole("button", { name: "Accept Phone" }).click();

  await page.goBack();
  await expect(page.getByRole("row", { name: /CLM-2026-000001/u })).toContainText(
    "In progress 1/21",
  );
  await page.goForward();
  await expect(claim).toBeVisible();
  await page.keyboard.press("Escape");
  await page.keyboard.press("j");
  await expect(claim).toBeVisible();
  // Another page of the app, then back again.
  await page.getByRole("link", { name: "Portfolio" }).click();
  await page.goBack();
  await expect(page.getByText(/^1 of 21 reviewed/u)).toBeVisible();

  const asked = page.waitForEvent("dialog");
  await page.close({ runBeforeUnload: true });
  const dialog = await asked;
  expect(dialog.type()).toBe("beforeunload");
  await dialog.dismiss();

  await page.getByRole("button", { name: "Undo Phone" }).click();
  await page.goto("/?open=demo-1");
  await expect(claim).toBeVisible();
});
