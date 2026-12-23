// PROTOTYPE (throwaway): captures the screenshots posted on #101.
// Run: bun src/claims/ui/prototype-ingest/screenshots.ts (dev server on :5173).
import { chromium, type Page } from "@playwright/test";

const BASE = "http://localhost:5173/";
const OUT = new URL("./screenshots/", import.meta.url).pathname;

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1440, height: 1000 },
  deviceScaleFactor: 1,
  colorScheme: "light",
});

async function shot(
  name: string,
  query: string,
  act?: (p: Page) => Promise<void>,
  fullPage = true,
) {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`${BASE}?${query}`);
  await page.waitForLoadState("networkidle");
  if (act) await act(page);
  // Full-page shots: hide the floating chrome that isn't part of the design.
  await page.addStyleTag({
    content: "[data-prototype-switcher], .fixed.right-4.bottom-4 { display: none !important; }",
  });
  await page.waitForTimeout(300);
  // Grow the viewport to the page, so sticky bars sit where they would at the end.
  if (fullPage) {
    const h = await page.evaluate(() => document.documentElement.scrollHeight);
    await page.setViewportSize({ width: 1440, height: Math.max(1000, h) });
    await page.waitForTimeout(200);
  }
  await page.screenshot({ path: `${OUT}${name}.png` });
  console.log(name);
}

const drop = (p: Page) => p.getByText("Drop a Proof of Loss PDF").first().click();

// A · Side-by-side
await shot("a-1-open", "variant=A");
await shot("a-2-uploading", "variant=A", async (p) => {
  await drop(p);
  await p.waitForTimeout(600);
});
await shot("a-3-extracting", "variant=A", async (p) => {
  await drop(p);
  await p.waitForTimeout(1800);
});
await shot("a-4-review-clean", "variant=A&stage=review&scenario=clean", async (p) => {
  await p.getByRole("button", { name: "Source of Email" }).hover();
  await p.getByRole("button", { name: "Source of Email" }).click();
});
await shot(
  "a-5-review-duplicate-submit-errors",
  "variant=A&stage=review&scenario=duplicate",
  async (p) => {
    await p.getByRole("button", { name: "Accept all not flagged" }).click();
    await p.getByRole("button", { name: "Submit review" }).click();
  },
);
await shot("a-6-review-failed", "variant=A&stage=review&scenario=failed");

// B · Guided queue
await shot("b-1-open", "variant=B", async (p) => {
  await p.getByText("No document yet?").click();
});
await shot("b-2-extracting", "variant=B", async (p) => {
  await drop(p);
  await p.waitForTimeout(1800);
});
await shot("b-3-card-low-confidence", "variant=B&stage=review&scenario=clean");
await shot("b-4-card-mismatch", "variant=B&stage=review&scenario=duplicate", async (p) => {
  await p.getByRole("button", { name: "Go to Region (state)" }).click();
});
await shot("b-5-summary", "variant=B&stage=review&scenario=duplicate", async (p) => {
  await p.getByRole("button", { name: "Summary", exact: true }).click();
  await p.getByRole("button", { name: "Accept the unflagged ones" }).click();
});

// C · Worklist + table
await shot("c-1-new-claim-dialog", "variant=C", async (p) => {
  await p.getByRole("button", { name: "New Claim" }).click();
});
await shot("c-2-worklist-extracting", "variant=C", async (p) => {
  await p.getByRole("button", { name: "New Claim" }).click();
  await drop(p);
  await p.waitForTimeout(1800);
});
await shot("c-3-table-attention", "variant=C&stage=review&scenario=clean");
await shot(
  "c-4-table-all-with-document",
  "variant=C&stage=review&scenario=duplicate",
  async (p) => {
    await p.getByText(/^All \(/).click();
    await p.getByRole("button", { name: /Region \(state\)/ }).click();
  },
);

await browser.close();
