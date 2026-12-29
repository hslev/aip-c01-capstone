import type { Locator, Page } from "@playwright/test";

import { useFakeCognito } from "./fake-cognito";
import { expect, test } from "./fixtures";

// Switching Persona in demo mode, from a fresh tab each time: these journeys store no
// Persona beforehand.

const REFUSAL = /^Only Adjusters can work on Claims/u;

function personaSection(page: Page): Locator {
  return page.getByRole("region", { name: "Persona" });
}

async function openPanel(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Open Dev Panel" }).click();
  await expect(personaSection(page)).toBeVisible();
}

async function choose(page: Page, name: string): Promise<void> {
  await openPanel(page);
  await personaSection(page).getByRole("button", { name }).click();
}

function signedInAs(page: Page, name: string): Locator {
  return page.getByRole("banner").getByText(name, { exact: true });
}

function claim(page: Page, sequence: number): Locator {
  return page.getByRole("row", { name: new RegExp(`CLM-2026-00000${sequence}`, "u") });
}

function stored(page: Page): Promise<Record<string, string>> {
  return page.evaluate(() => Object.fromEntries(Object.entries<string>(sessionStorage)));
}

// The main path: a fresh tab has no staff role, one click gives it one, one takes it back.
test("a developer becomes a Persona and goes back to themselves", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await page.goto("/");
  await expect(signedInAs(page, "Developer")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText(REFUSAL);

  await choose(page, "Adjuster (FL)");
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();
  await expect(claim(page, 1)).toContainText("Awaiting Review");
  await expect(claim(page, 2)).toContainText("Reviewed");
  await expect(claim(page, 3)).toBeHidden();
  expect(await stored(page)).toEqual({ persona: "adjuster-fl" });

  await openPanel(page);
  await expect(personaSection(page).getByRole("button", { name: "Adjuster (FL)" })).toBeDisabled();
  await expectNoSeriousA11yViolations();
  await personaSection(page).getByRole("button", { name: "Myself (Developer)" }).click();

  await expect(signedInAs(page, "Developer")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText(REFUSAL);
  expect(await stored(page)).toEqual({});
});

// The point of it all: the same screen, seen by somebody else.
test("a switch keeps the address, and hides another Adjuster's Claim", async ({ page }) => {
  await page.goto("/?open=demo-1");
  await choose(page, "Adjuster (FL)");
  await expect(page.getByRole("heading", { name: "CLM-2026-000001" })).toBeVisible();

  await choose(page, "Adjuster (TX)");

  await expect(page.getByRole("alert")).toHaveText("This doesn't exist, or it isn't yours.");
  await expect(page).toHaveURL(/\/\?open=demo-1$/u);
  await page.getByRole("banner").getByRole("link", { name: "My Claims" }).click();
  await expect(claim(page, 3)).toContainText("Likely Duplicate of CLM-2026-000001");
  await expect(page.getByRole("row")).toHaveCount(2);
});

// Each role without Claims meets the real refusal screen.
for (const name of ["Claims Supervisor (FL)", "Analyst", "Admin"]) {
  test(`${name} is refused My Claims`, async ({ page }) => {
    await page.goto("/");
    await choose(page, name);

    await expect(signedInAs(page, name)).toBeVisible();
    await expect(page.getByRole("alert")).toHaveText(REFUSAL);
  });
}

// Two Adjusters side by side, each for as long as it takes.
test("each tab keeps its own Persona over a refresh", async ({ page, context }) => {
  const other = await context.newPage();
  await page.goto("/");
  await other.goto("/");
  await choose(page, "Adjuster (FL)");
  await choose(other, "Adjuster (TX)");
  await expect(signedInAs(other, "Adjuster (TX)")).toBeVisible();

  await page.reload();
  await other.reload();

  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();
  await expect(signedInAs(other, "Adjuster (TX)")).toBeVisible();
});

// Signing in again must not bring a Persona back that nobody expects any more.
test("signing out forgets the Persona", async ({ page }) => {
  await page.goto("/");
  await choose(page, "Adjuster (FL)");
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  expect(await stored(page)).toEqual({});
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(signedInAs(page, "Developer")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveText(REFUSAL);
});

// Whoever stays for their Review stays who they are, also at the next refresh.
test("a switch asks before it loses an unsubmitted Review, and can be called off", async ({
  page,
}) => {
  await page.goto("/?open=demo-1");
  await choose(page, "Adjuster (FL)");
  const questions: string[] = [];
  let isStaying = true;
  page.on("dialog", (dialog) => {
    questions.push(dialog.type());
    void (isStaying ? dialog.dismiss() : dialog.accept());
  });
  await page.getByRole("button", { name: "Accept Phone" }).click();

  await choose(page, "Adjuster (TX)");
  await expect.poll(() => questions).toEqual(["beforeunload"]);
  await expect(page.getByText(/^1 of 21 reviewed/u)).toBeVisible();

  isStaying = false;
  await page.reload();
  await expect(page.getByText(/^0 of 21 reviewed/u)).toBeVisible();
  await expect(signedInAs(page, "Adjuster (FL)")).toBeVisible();

  await page.getByRole("button", { name: "Accept Phone" }).click();
  await choose(page, "Adjuster (TX)");
  await expect(signedInAs(page, "Adjuster (TX)")).toBeVisible();
  expect(questions).toHaveLength(3);
});

// Tool preferences belong to the developer, whoever they work as.
test("Dev Settings survive a switch", async ({ page }) => {
  await page.goto("/");
  await openPanel(page);
  const build = page.getByRole("button", { name: "Build & environment" });
  await build.click();
  await expect(build).toHaveAttribute("aria-expanded", "false");

  await personaSection(page).getByRole("button", { name: "Analyst" }).click();
  await expect(signedInAs(page, "Analyst")).toBeVisible();

  await openPanel(page);
  await expect(build).toHaveAttribute("aria-expanded", "false");
});

// Runs in the page. Reading the id would stop the app from starting.
function storePersonaThatMustNotBeRead(): void {
  sessionStorage.setItem("persona", "adjuster-fl");
  // oxlint-disable-next-line unicorn/consistent-function-scoping -- the page gets this function's text only (expires 2027-06-30)
  Storage.prototype.getItem = function getItem(this: Storage, key) {
    if (key === "persona") {
      throw new Error("the stored Persona was read");
    }
    const value: unknown = Reflect.get(this, key);
    return typeof value === "string" ? value : null;
  };
}

// A stored id must count for nothing on a deployed site, least of all in `prod`.
for (const environment of ["dev", "prod"] as const) {
  test(`a stored Persona is ignored in ${environment}`, async ({ page }) => {
    await useFakeCognito(page, { environment });
    await page.addInitScript(storePersonaThatMustNotBeRead);
    await page.goto("/");

    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
    const devPanel = page.getByRole("button", { name: "Open Dev Panel" });
    if (environment === "prod") {
      await expect(devPanel).toHaveCount(0);
      return;
    }
    await devPanel.click();
    await expect(page.getByRole("button", { name: "Build & environment" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Persona" })).toHaveCount(0);
  });
}
