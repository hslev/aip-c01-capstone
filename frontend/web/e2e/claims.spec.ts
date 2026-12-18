import { expect, test } from "./fixtures";

// Sample faked journey: the production build, served with the production CSP
// and a fake config.json, shows the fake api's claims. The fixture fails the
// test on any CSP violation; `expectNoSeriousA11yViolations` runs axe.
test("a claims handler sees the claims list on the start page", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Claims" })).toBeVisible();
  await expect(page.getByText("water damage")).toBeVisible();
  await expectNoSeriousA11yViolations();
});
