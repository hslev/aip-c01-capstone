import { AxeBuilder } from "@axe-core/playwright";
import { expect, test as base } from "@playwright/test";

type CspViolation = { directive: string; blockedUri: string; sample: string };

declare global {
  // oxlint-disable-next-line typescript/consistent-type-definitions -- augmenting Window needs interface merging (expires 2027-06-30)
  interface Window {
    cspViolations?: CspViolation[];
  }
}

type Fixtures = {
  failOnCspViolation: undefined;
  expectNoSeriousA11yViolations: () => Promise<void>;
};

// Every journey uses these fixtures, so every journey runs under the CSP check.
// The second fixture argument is named `run`, not Playwright's usual `use`, so
// Oxlint's rules-of-hooks doesn't mistake it for React's `use`.
export const test = base.extend<Fixtures>({
  // Records `securitypolicyviolation` events from the first script on and fails
  // the test if any fired (#34 §8): the CSP is tested, not hoped for. Playwright
  // init scripts are not subject to the page's CSP.
  failOnCspViolation: [
    async ({ page }, run) => {
      await page.addInitScript(() => {
        window.cspViolations = [];
        document.addEventListener("securitypolicyviolation", (event) => {
          window.cspViolations?.push({
            directive: event.violatedDirective,
            blockedUri: event.blockedURI,
            sample: event.sample,
          });
        });
      });
      await run(undefined);
      const violations = await page.evaluate(() => window.cspViolations ?? []);
      expect(violations, "securitypolicyviolation events (CSP violations)").toEqual([]);
    },
    { auto: true },
  ],
  // axe on the current page; serious and critical findings fail (#34 §9).
  expectNoSeriousA11yViolations: async ({ page }, run) => {
    await run(async () => {
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations
        .filter((v) => v.impact === "serious" || v.impact === "critical")
        .map((v) => `${v.id}: ${v.help}`);
      expect(serious, "serious/critical axe violations").toEqual([]);
    });
  },
});

export { expect };
