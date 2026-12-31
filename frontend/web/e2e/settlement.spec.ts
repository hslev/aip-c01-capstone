import type { Page } from "@playwright/test";

import { openDemo, openUploadTab, PROOF_OF_LOSS, signIn } from "./claims-steps";
import { serveFakeClaims } from "./fake-claims-server";
import { useFakeCognito } from "./fake-cognito";
import { expect, test } from "./fixtures";

// Demo mode has this Reviewed Claim with no items yet.
const REVIEWED = "/?open=demo-2";

async function typeItem(page: Page, [what, where, cost]: readonly [string, string, string]) {
  await page.getByLabel("What was damaged").fill(what);
  await page.getByLabel("Where it was").selectOption(where);
  await page.getByLabel("New cost", { exact: true }).fill(cost);
}

async function sidewaysScroll(page: Page): Promise<number> {
  return page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
}

// Everything an Adjuster does on the sheet, by keyboard where it matters: each step has
// to leave the focus somewhere useful, which only a real browser shows.
test("an Adjuster lists the damage on a Reviewed Claim", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await openDemo(page, { path: REVIEWED });
  await expect(page.getByLabel("Where it was")).toHaveValue("");
  await expectNoSeriousA11yViolations();

  await typeItem(page, ["Drywall, 620 sq ft", "Basement", "1,860"]);
  await page.getByRole("button", { name: "Add and start another" }).click();
  await expect(page.getByLabel("What was damaged")).toBeFocused();
  await typeItem(page, ["Sectional sofa", "Living area", "2400"]);
  await page.keyboard.press("Enter");

  await expect(page.getByRole("button", { name: "Add an item" })).toBeFocused();
  await expect(page.getByText("2 of at most 30 items · $4,260 to replace")).toBeVisible();
  await expect(page.getByText("All changes saved")).toBeVisible();

  const cost = page.getByLabel("New cost, item 2");
  await cost.fill("free");
  await cost.press("Enter");
  await expect(cost).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText("Enter an amount from $0.01 to $10,000,000.")).toBeVisible();
  await expectNoSeriousA11yViolations();
  await cost.fill("2,500");
  await cost.press("Enter");
  await expect(cost).toHaveValue("$2,500");

  await page.getByRole("button", { name: "Remove item 1" }).click();
  await expect(page.getByRole("button", { name: "Keep" })).toBeFocused();
  await expectNoSeriousA11yViolations();
  // Takes the question back. On the page itself it would leave the Claim.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Remove item 1" })).toBeFocused();
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("1 of at most 30 items · $2,500 to replace")).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Description, item 1")).toHaveValue("Drywall, 620 sq ft");

  // Saved, and not only shown: the page asks for the sheet again.
  await page.keyboard.press("Escape");
  await page.getByRole("link", { name: "CLM-2026-000002", exact: true }).click();
  await expect(page.getByText("2 of at most 30 items · $4,360 to replace")).toBeVisible();
});

// 1024 is where the table stops scrolling by itself, 390 a phone.
for (const width of [1440, 1024, 768, 390]) {
  test(`at ${width} px the settlement sheet doesn't scroll the page sideways`, async ({
    page,
    expectNoSeriousA11yViolations,
  }) => {
    await page.setViewportSize({ width, height: 844 });
    await openDemo(page, { path: REVIEWED });
    await typeItem(page, ["Drywall, 620 sq ft", "Below elevated floor", "10,000,000"]);
    expect(await sidewaysScroll(page)).toBe(0);
    await page.getByRole("button", { name: "Add item" }).click();
    await page.getByRole("button", { name: "Remove item 1" }).click();

    await expect(page.getByRole("alertdialog")).toBeVisible();
    await expect(page.getByText("This removes")).toBeInViewport({ ratio: 1 });
    expect(await sidewaysScroll(page)).toBe(0);
    await expectNoSeriousA11yViolations();
  });
}

// Through the real API code on the production bundle: the paths, the names on the wire,
// and money as whole cents.
test("a deployed site saves the sheet as it is changed", async ({ page }) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page);
  await signIn(page);
  await openUploadTab(page);
  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);
  await page.getByRole("button", { name: /unflagged/u }).click();
  await page.getByLabel("Policyholder", { exact: true }).fill("Pat Q. Holder");
  await page.getByRole("button", { name: "Submit review" }).click();

  // The next Claim or the list may have come up instead of this one.
  await page.getByRole("link", { name: "CLM-2026-000001", exact: true }).first().click();
  await typeItem(page, ["Desk", "Outside", "400.50"]);
  await page.getByRole("button", { name: "Add item" }).click();
  await expect(page.getByText("All changes saved")).toBeVisible();
  await page.getByLabel("Full replacement cost of the house").fill("310,000");
  await page.getByLabel("Full replacement cost of the house").press("Enter");

  await expect.poll(() => server.sheets.length).toBe(2);
  expect(server.sheets[1]).toMatchObject({
    revision: 1,
    items: [{ description: "Desk", location: "outside", replacement_cost_cents: 40_050 }],
    facts: { full_replacement_cost_cents: 31_000_000, below_floor_limits: "unknown" },
  });
});
