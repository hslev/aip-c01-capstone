// PROTOTYPE (throwaway): screenshots for #161. Run from frontend/web with the dev server up:
// bun src/claims/ui/prototype-settlement/screenshots.ts [filter]
import { chromium, type Page } from "@playwright/test";

const BASE = process.env["PROTO_URL"] ?? "http://localhost:5199/";
const OUT = new URL("./screenshots/", import.meta.url).pathname;
const filter = process.argv[2] ?? "";
const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1280, height: 900 },
  colorScheme: "light",
  // No fades: a picture taken halfway through one comes out squashed.
  reducedMotion: "reduce",
});
page.on("pageerror", (e) => {
  console.log("PAGE ERROR", e.message);
});

async function shot(name: string, query: string, act?: (p: Page) => Promise<void>) {
  if (!name.startsWith(filter)) return;
  await page.goto(`${BASE}?${query.startsWith("open=") ? "" : "open=demo-2&"}${query}`);
  await page.waitForLoadState("networkidle");
  await page.addStyleTag({
    content:
      "[data-prototype-switcher], .fixed.right-4.bottom-4 { display: none !important; } .fixed.bottom-12, thead.sticky { position: static !important; }",
  });
  try {
    await act?.(page);
  } catch (e) {
    console.log("ACT FAILED", name, String(e).slice(0, 300));
  }
  await page.waitForTimeout(250);
  await page.screenshot({ path: `${OUT}${name}.png`, fullPage: true });
  console.log(name);
}
const click = (name: string | RegExp) => (p: Page) =>
  p.getByRole("button", { name }).first().click();

for (const v of ["A", "B", "C"]) {
  const s = (scenario: string, act?: (p: Page) => Promise<void>, suffix = "") =>
    shot(`${v.toLowerCase()}-${scenario}${suffix}`, `variant=${v}&scenario=${scenario}`, act);
  await s("empty");
  await s("ready");
  await s("running");
  await s("recommended");
  await s("editing");
  await s("edited");
  await s("outdated");
  await s("failed");
  await s("blocked");
  await s("byhand");
  await s("unchecked");
  await s("gaps");
  await s("uninsured");
  await s("warnings");
  await s("proposed");
}
await shot("a-why-open", "variant=A&scenario=recommended", async (p) => {
  await click("Details of item 9")(p);
  await click("III.A.8.a.3")(p);
});
await shot("b-cite", "variant=B&scenario=recommended", async (p) => {
  await click("IV.9")(p);
});
await shot("b-edit-dialog", "variant=B&scenario=edited", async (p) => {
  await click("Change")(p);
});
await shot("c-weak", "variant=C&scenario=recommended", async (p) => {
  await click(/enclosure/)(p);
});
await shot("c-again-note", "variant=C&scenario=edited", click(/^Ask again/));
await shot("fields-plain", "variant=A&view=fields");
await shot("fields-picked", "variant=A&view=fields", (p) =>
  p.locator('[data-field="coverage_b.amount_claimed"]').click(),
);
await shot("fields-warnings", "variant=A&scenario=warnings&view=fields", (p) =>
  p.locator('[data-field="signature_present"]').click(),
);
await shot("fields-from-fact", "variant=B&scenario=ready", click("$250,000"));
await shot("path-document", "variant=A&view=document");
await shot("path-review", "open=demo-1&variant=A");
await shot("a-policy", "variant=A&scenario=recommended", async (p) => {
  await click("Details of item 9")(p);
  await click("III.A.8.a.3")(p);
  await p.setViewportSize({ width: 1280, height: 1300 });
  await click("Show in the Policy")(p);
});
await shot("a-cite-in-policy", "variant=A&scenario=editing", async (p) => {
  await p.setViewportSize({ width: 1440, height: 1300 });
  await click("Choose in the Policy")(p);
});
await shot("a-cite-words", "variant=A&scenario=editing", async (p) => {
  await p.setViewportSize({ width: 1440, height: 1300 });
  await click("Choose in the Policy")(p);
  // A real drag, held to the last words of one clause.
  const words = p.locator('[data-words="III.B.4.d"]').first();
  await words.scrollIntoViewIfNeeded();
  const box = await words.evaluate((el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    const rects = [...range.getClientRects()];
    const first = rects[0];
    return first === undefined ? null : { x: first.left, y: first.top + 8, right: first.right };
  });
  if (box === null) throw new Error("no words");
  await p.mouse.move(box.x + 2, box.y);
  await p.mouse.down();
  await p.mouse.move((box.x + box.right) / 2, box.y, { steps: 4 });
  await p.mouse.up();
  await click(/^Cite from/)(p);
});
await shot("a-removing", "variant=A&scenario=recommended", click("Remove item 6"));
await shot("a-removed", "variant=A&scenario=recommended", async (p) => {
  await click("Remove item 6")(p);
  await p.getByRole("button", { name: "Remove", exact: true }).click();
});
await shot("a-proposing", "variant=A&scenario=warnings", click("Accept recommendation"));
await shot("a-ask-discards", "variant=A&scenario=edited", click(/^Ask again/));
await shot("a-asked-again", "variant=A&scenario=outdated", async (p) => {
  await p.getByLabel("Age in years, item 5").fill("4");
  await click(/^Ask again/)(p);
  await p.getByRole("button", { name: "Ask again", exact: true }).click();
  await p.getByText("marked “Was” below").waitFor({ timeout: 20000 });
});
await shot("a-leaving", "variant=A&scenario=recommended", async (p) => {
  await click("Edit item 6")(p);
  await p.getByLabel("Your reasoning").fill("Photos show normal wear.");
  await p.getByRole("link", { name: "My Claims" }).first().click();
});
await shot("a-mistyped", "variant=A&scenario=recommended", async (p) => {
  await p.getByLabel("Age in years, item 4").fill("six");
  await p.keyboard.press("Enter");
});
await shot("row-editing", "variant=A&scenario=clean", click("Edit item 6"));
await shot("row-folded", "variant=A&scenario=clean", async (p) => {
  await click("Edit item 6")(p);
  await p.getByLabel("Your reasoning").fill("Photos show normal wear.");
  await click("Details of item 6")(p);
});
await shot("row-left", "variant=A&scenario=clean", async (p) => {
  await click("Edit item 6")(p);
  await p.getByLabel("Your reasoning").fill("Photos show normal wear.");
  await p.locator("[data-cancel]").click();
});
for (const way of ["row", "form", "list"]) {
  await shot(`add-${way}-closed`, `variant=A&scenario=clean&add=${way}`);
  await shot(`add-${way}-open`, `variant=A&scenario=clean&add=${way}`, async (p) => {
    await p.locator("[data-add]").click();
    if (way === "list") {
      await p
        .locator('[data-new="description"]')
        .fill(
          "Desk, living room, $450, 6 years\nBookshelf, 2 of them, $300\nLawn mower, garage, $620, 3 years",
        );
      return;
    }
    await p.locator('[data-new="description"]').fill("Desk");
    await p.locator('[data-new="cost"]').fill("450");
  });
  await shot(`add-${way}-empty`, `variant=A&scenario=empty&add=${way}`);
}
await browser.close();
