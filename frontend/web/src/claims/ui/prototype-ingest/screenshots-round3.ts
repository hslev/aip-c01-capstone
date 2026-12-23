// PROTOTYPE (throwaway): round-3 screenshots for #101 (where C1 shows the status change).
// Run: bun src/claims/ui/prototype-ingest/screenshots-round3.ts (dev server on :5173).
import { chromium, type Page } from "@playwright/test";

const BASE = "http://localhost:5173/";
const OUT = new URL("./screenshots/", import.meta.url).pathname;
const ID = "CLM-2026-00523";

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1440, height: 900 },
  colorScheme: "light",
});

async function load(query: string) {
  await page.goto(`${BASE}?${query}`);
  await page.waitForLoadState("networkidle");
  await page.addStyleTag({
    content: "[data-prototype-switcher], .fixed.right-4.bottom-4 { display: none !important; }",
  });
}

async function snap(name: string) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${OUT}${name}.png` });
  console.log(name);
}

async function acceptAll(p: Page) {
  const bulk = p.getByRole("button", { name: /^Accept \d+ unflagged$/ });
  if ((await bulk.count()) > 0) await bulk.click();
  for (let b = p.getByRole("button", { name: "Accept", exact: true }); (await b.count()) > 0;)
    await b.first().click();
}
const submit = (p: Page) => p.getByRole("button", { name: "Submit review" }).click();

// C1a · status in the header
await load(`variant=C1a&stage=review&open=${ID}`);
await acceptAll(page);
await submit(page);
await snap("r3-c1a-after-submit");

// C1b · status at the submit bar (All filter, so the page scrolls and the bar sticks)
await load(`variant=C1b&stage=review&open=${ID}`);
await page.getByText(/^All \(/).click();
await snap("r3-c1b-before-submit");
await acceptAll(page);
await submit(page);
await snap("r3-c1b-after-submit");

// C1c · toast + auto-advance
await load(`variant=C1c&stage=review&open=${ID}`);
await acceptAll(page);
await submit(page);
await snap("r3-c1c-advanced-to-next");
await acceptAll(page);
await submit(page);
await snap("r3-c1c-queue-empty-list");

await browser.close();
