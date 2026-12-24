import type { Locator, Page } from "@playwright/test";

import { expect, test } from "../e2e/fixtures";

// Signs in through Cognito's real pages as a user of
// `mise run //infra:users:cloud-test-users`.

// Playwright's own error for a failed `fill` quotes the text.
async function fillSecret(field: Locator, secret: string): Promise<void> {
  try {
    await field.fill(secret);
  } catch {
    throw new Error("the password could not be typed in");
  }
}

async function signInAsAnalyst(page: Page): Promise<void> {
  const password = process.env["E2E_ANALYST_PASSWORD"] ?? "";
  expect(password === "", "E2E_ANALYST_PASSWORD is missing: run `mise run :test:cloud`").toBe(
    false,
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.locator("input[name=username]:visible").fill("test-analyst");
  await page.locator("button[type=submit]:visible").click();
  await fillSecret(page.locator("input[name=password]:visible"), password);
  await page.locator("button[type=submit]:visible").click();
}

// The API refuses an Analyst; the page must say so instead of looking broken, and
// must not offer what they can't do.
test("an analyst is told that only adjusters work on claims", async ({ page }) => {
  await signInAsAnalyst(page);

  await expect(page.getByText("Test Analyst")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("alert")).toContainText("Only Adjusters can work on Claims", {
    timeout: 90_000,
  });
  await expect(page.getByRole("button", { name: "New Claim" })).toHaveCount(0);
});
