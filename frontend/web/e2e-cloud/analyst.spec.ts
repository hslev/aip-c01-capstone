import { expect, test } from "../e2e/fixtures";
import { signIn } from "./sign-in";

// The API refuses an Analyst; the page must say so instead of looking broken, and
// must not offer what they can't do.
test("an analyst is told that only adjusters work on claims", async ({ page }) => {
  await signIn(page, { username: "test-analyst", passwordFrom: "E2E_ANALYST_PASSWORD" });

  await expect(page.getByText("Test Analyst")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("alert")).toContainText("Only Adjusters can work on Claims", {
    timeout: 90_000,
  });
  await expect(page.getByRole("button", { name: "New Claim" })).toHaveCount(0);
});
