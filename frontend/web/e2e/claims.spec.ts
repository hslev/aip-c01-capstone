import { expect, test } from "./fixtures";

// Demo mode: the production build, served with the production CSP and the local
// config.json, starts signed in and shows the fake api's claims. The fixture
// fails the test on any CSP violation; `expectNoSeriousA11yViolations` runs axe.
test("an adjuster sees My Claims on the start page", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
  await expect(page.getByText("water damage")).toBeVisible();
  await expectNoSeriousA11yViolations();
});
