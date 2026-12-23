import { expect, test } from "bun:test";

import { devPanelEnabled } from "@/shared/dev-panel";

// The runtime config's environment alone decides whether the Dev Panel ships,
// so one build can serve every environment and prod never sees developer UI.
for (const [environment, enabled] of [
  ["local", true],
  ["dev", true],
  ["prod", false],
] as const) {
  test(`the Dev Panel is ${enabled ? "enabled" : "disabled"} in ${environment}`, () => {
    expect(devPanelEnabled({ environment })).toBe(enabled);
  });
}
