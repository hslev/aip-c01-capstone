import type { Locator, Page } from "@playwright/test";

import { expect } from "./fixtures";

// What the journeys that switch Persona do, in `local` and in `dev`.

export const REFUSAL = /^Only Adjusters can work on Claims/u;

export function personaSection(page: Page): Locator {
  return page.getByRole("region", { name: "Persona" });
}

export function devPanelButton(page: Page): Locator {
  return page.getByRole("button", { name: "Open Dev Panel" });
}

export async function openPanel(page: Page): Promise<void> {
  await devPanelButton(page).click();
  await expect(personaSection(page)).toBeVisible();
}

export async function choose(page: Page, name: string): Promise<void> {
  await openPanel(page);
  await personaSection(page).getByRole("button", { name }).click();
}

export function signedInAs(page: Page, name: string): Locator {
  return page.getByRole("banner").getByText(name, { exact: true });
}

export function stored(page: Page): Promise<Record<string, string>> {
  return page.evaluate(() => Object.fromEntries(Object.entries<string>(sessionStorage)));
}
