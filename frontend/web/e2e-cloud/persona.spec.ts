import type { Page } from "@playwright/test";

import { expect, test } from "../e2e/fixtures";
import { choose, REFUSAL, signedInAs } from "../e2e/persona-steps";
import { signIn } from "./sign-in";

// Covers a sign-in and a reload.
const SIGN_IN = { timeout: 30_000 };
// Aurora may have to wake.
const FIRST_ANSWER = { timeout: 90_000 };

async function expectRefusal(page: Page): Promise<void> {
  await expect(page.getByRole("alert")).toContainText(REFUSAL, FIRST_ANSWER);
  await expect(page.getByRole("button", { name: "New Claim" })).toHaveCount(0);
}

// The faked journeys can't show that the real APIs take a Persona's token and apply its
// role. Opens no Claim, so there is nothing to clean up.
test("a developer becomes an adjuster, then an analyst, and goes back", async ({ page }) => {
  // Two waits for Aurora don't fit in the usual time.
  test.setTimeout(240_000);
  await signIn(page, { username: "test-developer", passwordFrom: "E2E_DEVELOPER_PASSWORD" });
  await expect(signedInAs(page, "Test Developer")).toBeVisible(SIGN_IN);
  await expectRefusal(page);

  await choose(page, "Adjuster (FL)");
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible(SIGN_IN);
  // Only an answered list shows either: it may have Claims from other tests, or none.
  await expect(page.getByRole("table").or(page.getByText("You have no claims yet."))).toBeVisible(
    FIRST_ANSWER,
  );
  await expect(page.getByRole("alert")).toHaveCount(0);

  await choose(page, "Analyst");
  await expect(signedInAs(page, "Analyst")).toBeVisible(SIGN_IN);
  await expectRefusal(page);

  await choose(page, "Myself (Test Developer)");
  await expect(signedInAs(page, "Test Developer")).toBeVisible(SIGN_IN);
  await expectRefusal(page);
});
