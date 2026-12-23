import { expect, test } from "bun:test";
import { render, screen } from "@testing-library/react";

import type { AppConfig } from "@/shared/config";
import { DevPanelGate } from "@/shared/dev-panel";

const base: Omit<AppConfig, "environment"> = {
  apiUrl: "https://api.example.com",
  cognito: {
    userPoolId: "eu-central-1_example",
    userPoolClientId: "example-client-id",
    domain: "auth.example.com",
  },
};

function configFor(environment: AppConfig["environment"]): AppConfig {
  return { ...base, environment };
}

// Developers reach the Dev Panel through its button wherever it is enabled.
for (const environment of ["local", "dev"] as const) {
  test(`the Dev Panel button shows in ${environment}`, async () => {
    render(<DevPanelGate config={configFor(environment)} />);

    expect(await screen.findByRole("button", { name: /^Open Dev Panel/ })).toBeDefined();
  });
}

// prod must never show developer UI. The shell loads lazily, so a local gate
// renders beside the prod one: once its button appears, the shell has loaded,
// and a second button would have come from the prod gate.
test("the Dev Panel button never shows in prod", async () => {
  render(
    <>
      <DevPanelGate config={configFor("prod")} />
      <DevPanelGate config={configFor("local")} />
    </>,
  );

  expect(await screen.findAllByRole("button", { name: /^Open Dev Panel/ })).toHaveLength(1);
});
