import type { Locator, Page } from "@playwright/test";

import { expect } from "../e2e/fixtures";

// Signs in through Cognito's real pages as a user of
// `mise run //infra:users:cloud-test-users`.

// Playwright's own error for a failed `fill` quotes the text.
async function fillSecret(field: Locator, secret: string): Promise<void> {
  try {
    await field.fill(secret);
  } catch {
    throw new Error("the password could not be typed in");
  }
}

export async function signIn(
  page: Page,
  { username, passwordFrom }: { username: string; passwordFrom: string },
): Promise<void> {
  const password = process.env[passwordFrom] ?? "";
  expect(password === "", `${passwordFrom} is missing: run \`mise run :test:cloud\``).toBe(false);
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.locator("input[name=username]:visible").fill(username);
  await page.locator("button[type=submit]:visible").click();
  await fillSecret(page.locator("input[name=password]:visible"), password);
  await page.locator("button[type=submit]:visible").click();
}
