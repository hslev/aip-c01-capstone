import type { Page } from "@playwright/test";

import { openDemo } from "./claims-steps";
import { expect, test } from "./fixtures";

// Demo mode, whose made-up document has a text or a choice of every kind.
async function openWholeReview(page: Page, viewport: { width: number; height: number }) {
  await page.setViewportSize(viewport);
  await openDemo(page, { path: "/?open=demo-1" });
  await page.getByRole("button", { name: "All (21)" }).click();
}

// The names of the controls whose text is wider than the room they give it.
async function cutOffValues(page: Page): Promise<(string | null)[]> {
  return page.locator("td input, td select").evaluateAll((controls) => {
    const context = document.createElement("canvas").getContext("2d");
    return controls.flatMap((control) => {
      const isSelect = control instanceof HTMLSelectElement;
      if (context === null || !(isSelect || control instanceof HTMLInputElement)) {
        return ["?"];
      }
      const { font, paddingLeft, paddingRight } = getComputedStyle(control);
      context.font = font;
      // Of a list, every choice: each of them may be the value.
      const texts = isSelect ? [...control.options].map(({ text }) => text) : [control.value];
      const needed = Math.max(...texts.map((text) => context.measureText(text).width));
      const room = control.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight);
      return needed > room ? [control.getAttribute("aria-label")] : [];
    });
  });
}

async function sidewaysScroll(page: Page): Promise<number> {
  return page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
}

// 1440 with the crop open is where values are compared, 1280 the narrowest screen with
// both side by side, 1024 a tablet and 390 a phone.
for (const width of [1440, 1280, 1024, 768, 390]) {
  test(`at ${width} px every value of a Review can be read, also beside the document`, async ({
    page,
    expectNoSeriousA11yViolations,
  }) => {
    await openWholeReview(page, { width, height: 844 });
    expect(await cutOffValues(page)).toEqual([]);
    expect(await sidewaysScroll(page)).toBe(0);

    await page.getByRole("button", { name: "Occupancy", exact: true }).click();
    await expect(page.getByRole("figure")).toBeVisible();

    expect(await cutOffValues(page)).toEqual([]);
    expect(await sidewaysScroll(page)).toBe(0);
    await expectNoSeriousA11yViolations();

    await page.getByRole("button", { name: /unflagged/u }).click();
    await page.getByRole("button", { name: "Accept Phone" }).click();
    await page.getByRole("button", { name: "Accept Email" }).click();
    await page.getByRole("textbox", { name: "Contents: amount claimed" }).fill("$12,480.00");
    expect(await cutOffValues(page)).toEqual([]);
    expect(await sidewaysScroll(page)).toBe(0);
    await page.getByRole("button", { name: "Submit review" }).click();
    await page.getByRole("link", { name: "CLM-2026-000001", exact: true }).click();
    await expect(page.getByRole("cell", { name: "Corrected" })).toBeVisible();
    expect(await sidewaysScroll(page)).toBe(0);
  });
}

async function expectDocumentAndFieldInView(page: Page, name: string): Promise<void> {
  const field = page.getByRole("button", { name, exact: true });
  // From the top edge of the screen, where the crop comes to lie on a phone.
  await field.evaluate((button) => {
    button.scrollIntoView({ block: "start" });
  });
  await field.click();

  const crop = page.getByRole("figure", { name: new RegExp(`^${name}`, "u") });
  await expect(crop).toBeInViewport({ ratio: 1 });
  await expect(field).toBeFocused();
  // Neither the crop nor the bar at the bottom covers it.
  await expect
    .poll(() =>
      field.evaluate((button) => {
        const { left, top, height } = button.getBoundingClientRect();
        return document.elementFromPoint(left + 2, top + height / 2) === button;
      }),
    )
    .toBe(true);
}

// On a narrow screen the crop used to open below the whole table, where nobody saw it.
// At 1280 px the rows change their height when it opens beside them.
for (const width of [1280, 390]) {
  test(`at ${width} px a field's place in the document opens in view, and the field stays in view`, async ({
    page,
  }) => {
    await openWholeReview(page, { width, height: 844 });
    await expectDocumentAndFieldInView(page, "Date signed");
    await expectDocumentAndFieldInView(page, "Policy number");
    await expectDocumentAndFieldInView(page, "Building type");

    const panel = page.getByRole("region", { name: "Document" });
    await panel.getByRole("button", { name: "Show the whole page" }).click();
    await expect(panel.getByRole("button", { name: "Close the document" })).toBeInViewport();
    await panel.getByRole("button", { name: "Close the document" }).click();
    await expect(page.getByRole("button", { name: "Building type", exact: true })).toBeFocused();
  });
}
