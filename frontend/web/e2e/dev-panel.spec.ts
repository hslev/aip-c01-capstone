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

// Clicks the first collapsed section trigger until none is left; one click at
// a time, since each expansion moves the triggers below it.
async function expandEverySection(sheet: Locator): Promise<void> {
  const collapsed = sheet.getByRole("heading").getByRole("button", { expanded: false });
  if ((await collapsed.count()) === 0) {
    return;
  }
  await collapsed.first().click();
  await expandEverySection(sheet);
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

// Every Dev Tool section (#88), expanded at once, stays accessible and loads
// its chunk under the production CSP. Build & environment starts expanded.
test("a developer expands every Dev Panel section", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.goto("/");
  const button = page.getByRole("button", { name: "Open Dev Panel" });
  const sheet = page.getByRole("dialog", { name: "Dev Panel" });
  await openSheet(button, sheet);

  const build = sheet.getByRole("region", { name: "Build & environment" });
  await expect(build).toContainText(version);
  await expect(build.getByText("API", { exact: true })).toBeVisible();
  await expect(build).toContainText("https://api.invalid");

  await expandEverySection(sheet);
  await expect(sheet.getByRole("heading").getByRole("button", { expanded: false })).toHaveCount(0);
  await sheet.evaluate(async (el) => {
    await Promise.all(el.getAnimations({ subtree: true }).map(async (a) => a.finished));
  });
  await expectNoSeriousA11yViolations();
});
