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
  await expect(page).toHaveTitle("AIP-C01 Capstone");
  await expect(page.getByRole("button", { name: "Open Dev Panel" })).toContainText("Myself");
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

const TITLE = "AIP-C01 Capstone";

// What each role must look like, as the hue that a colour has on the colour wheel.
const HUES = {
  blue: [190, 250],
  violet: [251, 290],
  green: [130, 175],
  red: [335, 360],
} as const;

const LOOKS = [
  ["Adjuster (FL)", "blue"],
  ["Adjuster (TX)", "blue"],
  ["Claims Supervisor (FL)", "violet"],
  ["Analyst", "green"],
  ["Admin", "red"],
] as const;

// The hue of an element's background, or null if it has none. The canvas turns whatever
// notation the browser reports into red, green and blue.
function backgroundHue(element: Locator): Promise<number | null> {
  return element.evaluate((el) => {
    const context = document.createElement("canvas").getContext("2d");
    if (context === null) {
      throw new Error("no canvas");
    }
    context.fillStyle = getComputedStyle(el).backgroundColor;
    context.fillRect(0, 0, 1, 1);
    const [r = 0, g = 0, b = 0, alpha = 0] = context.getImageData(0, 0, 1, 1).data;
    const max = Math.max(r, g, b);
    const range = max - Math.min(r, g, b);
    if (alpha === 0 || range === 0) {
      return null;
    }
    const sextant =
      max === r ? (g - b) / range : max === g ? (b - r) / range + 2 : (r - g) / range + 4;
    return (sextant * 60 + 360) % 360;
  });
}

async function expectHue(element: Locator, colour: keyof typeof HUES): Promise<void> {
  const [from, to] = HUES[colour];
  // Polled, because the button fades from one colour to the next.
  await expect.poll(() => backgroundHue(element)).toBeGreaterThanOrEqual(from);
  await expect.poll(() => backgroundHue(element)).toBeLessThanOrEqual(to);
}

function dot(page: Page, name: string): Locator {
  return personaSection(page).getByRole("button", { name }).locator("[aria-hidden]").first();
}

// Nobody should mistake whose view they look at, whatever their colour scheme.
for (const colorScheme of ["light", "dark"] as const) {
  test(`role colours, the button and the tab title say who you are in ${colorScheme}`, async ({
    page,
    expectNoSeriousA11yViolations,
  }) => {
    // Six reloads, each checked with axe.
    test.slow();
    await page.emulateMedia({ colorScheme });
    await page.goto("/");
    const button = page.getByRole("button", { name: "Open Dev Panel" });
    await expect(button).toHaveText(/local\s*Myself$/u);
    await expect(page).toHaveTitle(TITLE);
    expect(await backgroundHue(button)).toBeNull();

    await openPanel(page);
    expect(await backgroundHue(dot(page, "Myself"))).toBeNull();
    for (const [name, colour] of LOOKS) {
      // oxlint-disable-next-line no-await-in-loop -- one page, one step after the other (expires 2027-06-30)
      await expectHue(dot(page, name), colour);
    }
    await page.keyboard.press("Escape");

    for (const [name, colour] of LOOKS) {
      /* oxlint-disable no-await-in-loop -- one page, one step after the other (expires 2027-06-30) */
      await choose(page, name);
      await expect(button).toContainText(name);
      await expect(page).toHaveTitle(`${name} · ${TITLE}`);
      await expectHue(button, colour);
      await expectNoSeriousA11yViolations();
      /* oxlint-enable no-await-in-loop */
    }
  });

  test(`the legend works by keyboard in ${colorScheme}`, async ({
    page,
    expectNoSeriousA11yViolations,
  }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto("/");
    await openPanel(page);
    const info = page.getByRole("button", { name: "What the colours mean" });
    const legend = page.getByRole("dialog", { name: "What the colours mean" });

    await info.focus();
    await page.keyboard.press("Enter");
    await expect(legend).toContainText("Claims Supervisor");
    await expectNoSeriousA11yViolations();

    await page.keyboard.press("Escape");
    await expect(legend).toBeHidden();
    await expect(personaSection(page)).toBeVisible();
    await expect(info).toBeFocused();
  });
}

// The reminder matters as much on a phone, where the badge has no room.
test("the button names the Persona on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto("/");
  await choose(page, "Claims Supervisor (FL)");

  const button = page.getByRole("button", { name: "Open Dev Panel" });
  await expect(button.getByText("Claims Supervisor (FL)")).toBeInViewport({ ratio: 1 });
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
    // Nobody can switch here, so the button names the build, not a Persona.
    await expect(devPanel).toContainText(/v\d+\.\d+\.\d+$/u);
    await devPanel.click();
    await expect(page.getByRole("button", { name: "Build & environment" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Persona" })).toHaveCount(0);
  });
}
