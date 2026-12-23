import { expect, test } from "bun:test";
import { fireEvent, screen, within } from "@testing-library/react";

import { DevPanelGate } from "@/shared/dev-panel";
import { buildEnvironmentTool } from "@/shared/dev-panel/build-environment-tool";

import { testConfig } from "../../../test/config";
import { renderWithQueryClient } from "../../../test/render";

const config = testConfig({ environment: "dev", apiUrl: "https://api.dev.example.com" });

// Developers read which build and which environment they are looking at.
// Metadata comes from bunfig.toml's test define; the config is the injected one.
test("Build & environment shows the build metadata and the runtime config", async () => {
  renderWithQueryClient(
    <DevPanelGate config={config} loadTools={async () => [buildEnvironmentTool]} />,
  );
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
    ["API", "https://api.dev.example.com"],
  ]);
});
