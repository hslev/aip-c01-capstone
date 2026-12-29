import type { Page } from "@playwright/test";

import { openDemo } from "./claims-steps";
import { expect, test } from "./fixtures";

// The app theme (#86): shadcn's neutral tokens follow the OS colour scheme
// (Device mode), and a `light` or `dark` class on <html> pins one. Runs are
// compared with each other, not with oklch values, so a token tweak doesn't
// break the journey.

type Scheme = "light" | "dark";

function bodyBackground(page: Page): Promise<string> {
  return page.evaluate(() => getComputedStyle(document.body).backgroundColor);
}

async function pinScheme(page: Page, scheme: Scheme): Promise<void> {
  await page.evaluate((cls) => {
    document.documentElement.classList.add(cls);
  }, scheme);
}

async function openClaims(page: Page, scheme: Scheme): Promise<void> {
  await page.emulateMedia({ colorScheme: scheme });
  await openDemo(page);
  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
}

// Device mode is the default, so a user's OS preference must restyle the app.
test("the app follows the device's colour scheme", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await openClaims(page, "light");
  const light = await bodyBackground(page);
  await expectNoSeriousA11yViolations();

  await openClaims(page, "dark");
  const dark = await bodyBackground(page);
  await expectNoSeriousA11yViolations();

  expect(dark).not.toBe(light);
});

// Light and Dark modes pin the scheme by class, so it must win over the OS.
test("a class on the root pins the colour scheme against the device", async ({ page }) => {
  await openClaims(page, "light");
  const light = await bodyBackground(page);
  await openClaims(page, "dark");
  const dark = await bodyBackground(page);

  await pinScheme(page, "light");
  expect(await bodyBackground(page)).toBe(light);

  await openClaims(page, "light");
  await pinScheme(page, "dark");
  expect(await bodyBackground(page)).toBe(dark);
});

for (const scheme of ["light", "dark"] as const) {
  // Outline buttons once rendered transparent without the theme tokens (#86).
  test(`the outline button shows a border and a background in ${scheme}`, async ({ page }) => {
    await openClaims(page, scheme);
    const button = page.getByRole("button", { name: "Sign out" });

    const colours = await button.evaluate((el) => {
      const style = getComputedStyle(el);
      return { border: style.borderTopColor, background: style.backgroundColor };
    });

    const transparent = ["transparent", "rgba(0, 0, 0, 0)"];
    expect(transparent).not.toContain(colours.border);
    expect(transparent).not.toContain(colours.background);
  });
}
