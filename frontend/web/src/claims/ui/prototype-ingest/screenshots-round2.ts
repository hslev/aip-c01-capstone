// PROTOTYPE (throwaway): round-2 screenshots for #101 (C's navigation shells).
// Run: bun src/claims/ui/prototype-ingest/screenshots-round2.ts (dev server on :5173).
import { chromium, type Page } from "@playwright/test";

const BASE = "http://localhost:5173/";
const OUT = new URL("./screenshots/", import.meta.url).pathname;
const ID = "CLM-2026-00523";

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1440, height: 1000 },
  colorScheme: "light",
});

async function load(query: string) {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`${BASE}?${query}`);
  await page.waitForLoadState("networkidle");
}

async function snap(name: string, fullPage = true) {
  await page.addStyleTag({
    content: "[data-prototype-switcher], .fixed.right-4.bottom-4 { display: none !important; }",
  });
  await page.waitForTimeout(250);
  if (fullPage) {
    const h = await page.evaluate(() => document.documentElement.scrollHeight);
    await page.setViewportSize({ width: 1440, height: Math.max(1000, h) });
    await page.waitForTimeout(150);
  }
  await page.screenshot({ path: `${OUT}${name}.png` });
  await page.setViewportSize({ width: 1440, height: 1000 });
  console.log(name);
}

const acceptUnflagged = (p: Page) =>
  p.getByRole("button", { name: /^Accept \d+ unflagged$/ }).click();
async function acceptAllAndSubmit(p: Page) {
  // After browser Back the unflagged ones are already accepted, so the button is gone.
  const bulk = p.getByRole("button", { name: /^Accept \d+ unflagged$/ });
  if ((await bulk.count()) > 0) await bulk.click();
  for (let b = p.getByRole("button", { name: "Accept", exact: true }); (await b.count()) > 0;)
    await b.first().click();
  await p.getByRole("button", { name: "Submit review" }).click();
}

// C1 · Breadcrumb + pager
await load(`variant=C1&stage=review&open=${ID}`);
await snap("r2-c1-1-review-breadcrumb-pager", false);
await acceptUnflagged(page);
await page.keyboard.press("Escape");
await snap("r2-c1-2-list-in-progress");
await page.goBack(); // browser Back reopens the review, decisions intact
await acceptAllAndSubmit(page);
await snap("r2-c1-3-submitted-next", false);

// C2 · Split view
await load("variant=C2&stage=review");
await snap("r2-c2-1-empty", false);
await page.keyboard.press("j");
await acceptUnflagged(page);
await snap("r2-c2-2-review-rail");
await page.getByRole("button", { name: "Show document" }).click();
await snap("r2-c2-3-review-with-document");

// C3 · Sheet over list
await load(`variant=C3&stage=review&open=${ID}`);
await acceptUnflagged(page);
await snap("r2-c3-1-sheet", false);
await page.keyboard.press("Escape");
await snap("r2-c3-2-list-after-close", false);

await browser.close();
