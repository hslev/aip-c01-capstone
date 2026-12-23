// PROTOTYPE (throwaway): round-4 screenshots for #101 (C1c, breadcrumb sized evenly).
// Run: bun src/claims/ui/prototype-ingest/screenshots-round4.ts (dev server on :5173).
import { chromium, type Page } from "@playwright/test";

const BASE = "http://localhost:5173/";
const OUT = new URL("./screenshots/", import.meta.url).pathname;

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1440, height: 900 },
  colorScheme: "light",
});
await page.goto(`${BASE}?variant=C1c&stage=review&open=CLM-2026-00523`);
await page.waitForLoadState("networkidle");
await page.addStyleTag({
  content: "[data-prototype-switcher], .fixed.right-4.bottom-4 { display: none !important; }",
});

async function snap(name: string) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${OUT}${name}.png` });
  console.log(name);
}
async function acceptAllAndSubmit(p: Page) {
  const bulk = p.getByRole("button", { name: /^Accept \d+ unflagged$/ });
  if ((await bulk.count()) > 0) await bulk.click();
  for (let b = p.getByRole("button", { name: "Accept", exact: true }); (await b.count()) > 0;)
    await b.first().click();
  await p.getByRole("button", { name: "Submit review" }).click();
}

await snap("r4-c1c-review");
await acceptAllAndSubmit(page);
await snap("r4-c1c-advanced-to-next");
await browser.close();
