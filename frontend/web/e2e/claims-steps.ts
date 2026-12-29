import type { Page } from "@playwright/test";

// What several journeys do on their way.
export const PROOF_OF_LOSS = {
  name: "proof-of-loss.pdf",
  mimeType: "application/pdf",
  buffer: Buffer.from("%PDF-1.7"),
};

// Opens the site in demo mode as a Persona, Adjuster (FL) unless given: a fresh tab is
// "Developer", who has no Claims. The id is stored again on every load, so a journey that
// switches or signs out starts without this.
export async function openDemo(
  page: Page,
  { path = "/", persona = "adjuster-fl" }: { path?: string; persona?: string } = {},
): Promise<void> {
  await page.addInitScript((id) => {
    sessionStorage.setItem("persona", id);
  }, persona);
  await page.goto(path);
}

export async function openUploadTab(page: Page): Promise<void> {
  await page.getByRole("button", { name: "New Claim" }).click();
  await page.getByRole("tab", { name: "Upload a Proof of Loss" }).click();
}

export async function signIn(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Continue" }).click();
}
