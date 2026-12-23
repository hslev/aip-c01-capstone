import { readFileSync } from "node:fs";

import type { Locator } from "@playwright/test";

import { expect, test } from "./fixtures";

// The Dev Panel (#87): in local (the fake config) a button in the bottom-right
// corner shows the build's version and opens a non-modal side sheet. Running
// under the production CSP also proves the lazy shell chunk loads under it.

const version = readFileSync(new URL("../../../VERSION", import.meta.url), "utf8").trim();

// Opens the sheet and waits until it has settled as a user would see it: focus
// has moved in and the slide-in has finished. Radix starts listening for
// outside clicks only after the sheet mounts, so an instant click could race it.
async function openSheet(button: Locator, sheet: Locator): Promise<void> {
  await button.click();
  await expect(sheet.getByRole("button", { name: "Close Dev Panel" })).toBeFocused();
  await sheet.evaluate(async (el) => {
    await Promise.all(el.getAnimations().map(async (a) => a.finished));
  });
}

test("a developer opens and closes the Dev Panel from the bottom-right corner", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.goto("/");
  const button = page.getByRole("button", { name: "Open Dev Panel" });
  const sheet = page.getByRole("dialog", { name: "Dev Panel" });
  await expect(button).toContainText(`v${version}`);

  const box = await button.boundingBox();
  const viewport = page.viewportSize();
  expect(box).not.toBeNull();
  expect(viewport).not.toBeNull();
  if (box !== null && viewport !== null) {
    expect(viewport.width - (box.x + box.width)).toBeLessThan(32);
    expect(viewport.height - (box.y + box.height)).toBeLessThan(32);
  }

  await openSheet(button, sheet);
  await expectNoSeriousA11yViolations();

  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(button).toBeFocused();

  await openSheet(button, sheet);
  // Left of the sheet, which takes at most three quarters of the width.
  await page.mouse.click(10, 10);
  await expect(sheet).toBeHidden();
});
