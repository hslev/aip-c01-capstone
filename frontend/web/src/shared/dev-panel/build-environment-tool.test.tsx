import { expect, test } from "bun:test";
import { fireEvent, render, screen, within } from "@testing-library/react";

import type { AppConfig } from "@/shared/config";
import { DevPanelGate } from "@/shared/dev-panel";
import { buildEnvironmentTool } from "@/shared/dev-panel/build-environment-tool";

const config: AppConfig = {
  environment: "dev",
  apiUrl: "https://api.dev.example.com",
  cognito: {
    userPoolId: "eu-central-1_example",
    userPoolClientId: "example-client-id",
    domain: "auth.example.com",
  },
};

// Developers read which build and which environment they are looking at.
// Metadata comes from bunfig.toml's test define; the config is the injected one.
test("Build & environment shows the build metadata and the runtime config", async () => {
  render(<DevPanelGate config={config} loadTools={async () => [buildEnvironmentTool]} />);
  fireEvent.click(await screen.findByRole("button", { name: /^Open Dev Panel/ }));

  const section = screen.getByRole("region", { name: "Build & environment" });
  const fields = within(section)
    .getAllByRole("term")
    .map((term) => [term.textContent, term.nextElementSibling?.textContent]);
  expect(fields).toEqual([
    ["Version", "9.9.9"],
    ["Commit", "unknown"],
    ["Build time", "2000-01-01T00:00:00.000Z"],
    ["Environment", "dev"],
    ["API URL", "https://api.dev.example.com"],
  ]);
});
