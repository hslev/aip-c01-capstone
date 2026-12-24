import type { Page } from "@playwright/test";

import { openUploadTab, PROOF_OF_LOSS, signIn } from "./claims-steps";
import { serveFakeClaims } from "./fake-claims-server";
import { useFakeCognito } from "./fake-cognito";
import { expect, test } from "./fixtures";

// How much of the picture is print. A canvas that stayed empty has none.
async function darkPixels(page: Page): Promise<number> {
  return page.locator("canvas").evaluate((canvas) => {
    if (!(canvas instanceof HTMLCanvasElement) || canvas.width === 0) {
      return 0;
    }
    const context = canvas.getContext("2d");
    const data = context?.getImageData(0, 0, canvas.width, canvas.height).data ?? [];
    let dark = 0;
    for (let at = 0; at < data.length; at += 4) {
      const isDark = (data[at] ?? 255) < 100 && (data[at + 1] ?? 255) < 100;
      dark += isDark && (data[at + 3] ?? 0) > 0 ? 1 : 0;
    }
    return dark;
  });
}

// Through the real API code and pdf.js on the production bundle: its worker, its
// fonts and its canvas all have to get past the CSP. The token stays with the API.
test("a deployed site shows a field in the PDF, and sends the Review", async ({
  page,
  expectNoSeriousA11yViolations,
}) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page);
  await signIn(page);
  await openUploadTab(page);
  await page.getByLabel("Choose a Proof of Loss").setInputFiles(PROOF_OF_LOSS);

  await page.getByRole("button", { name: "Policyholder", exact: true }).click();

  await expect(page.getByRole("figure", { name: /Policyholder/u })).toBeVisible();
  await expect.poll(() => darkPixels(page)).toBeGreaterThan(200);
  expect(server.downloads).toHaveLength(1);
  expect(server.downloads[0]?.headers()["authorization"]).toBeUndefined();
  await expectNoSeriousA11yViolations();

  await page.getByRole("button", { name: /unflagged/u }).click();
  await page.getByLabel("Policyholder", { exact: true }).fill("Pat Q. Holder");
  await page.getByRole("button", { name: "Submit review" }).click();

  await expect(page.getByText("Reviewed", { exact: true }).first()).toBeVisible();
  expect(server.reviews).toHaveLength(1);
  expect(server.reviews[0]).toHaveProperty(["fields", "policyholder_name"], {
    decision: "correct",
    value: "Pat Q. Holder",
  });
});
