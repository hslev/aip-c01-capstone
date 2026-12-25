import { expect, test } from "./fixtures";

// The `cloud` test that proves a merge reached the site reads this tag
// (backend/tooling/staff-users, test_deployed_site_cloud.py).
test("the page names the commit it was built from", async ({ page }) => {
  await page.goto("/");

  await expect(page.locator('meta[name="commit"]')).toHaveAttribute("content", /^[0-9a-f]{40}$/u);
});
