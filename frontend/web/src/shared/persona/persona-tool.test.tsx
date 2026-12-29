import { expect, test } from "bun:test";
import { act, fireEvent, screen, within } from "@testing-library/react";

import { createDevTools } from "@/dev-tools";
import { DevPanelGate } from "@/shared/dev-panel";
import { createPersonaSwitch, type PersonaSwitch } from "@/shared/persona";

import { testConfig } from "../../../test/config";
import { renderWithQueryClient } from "../../../test/render";

async function openPanel(personaSwitch: PersonaSwitch | null): Promise<void> {
  renderWithQueryClient(
    <DevPanelGate
      config={testConfig({ environment: "local" })}
      loadTools={async () => createDevTools({ personaSwitch })}
    />,
  );
  fireEvent.click(await screen.findByRole("button", { name: /^Open Dev Panel/ }));
}

function openPanelAs(storedId: string | null): Promise<void> {
  if (storedId !== null) {
    sessionStorage.setItem("persona", storedId);
  }
  return openPanel(createPersonaSwitch({ ownName: "Developer" }));
}

function rows(): HTMLElement[] {
  const section = screen.getByRole("region", { name: "Persona" });
  return within(section).getAllByRole("button");
}

function currentRows(): string[] {
  return rows()
    .filter((row) => row.getAttribute("aria-current") === "true")
    .map((row) => row.textContent ?? "");
}

// A developer picks by name, role and Region, so all three are there without a click.
test("the Persona section comes first, open, with yourself and the five Personas", async () => {
  await openPanelAs(null);

  const headings = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
  expect(headings).toEqual(["Persona", "Build & environment"]);
  expect(rows().map((row) => row.textContent)).toEqual([
    "Myself (Developer)Role: noneRegion: none",
    "Adjuster (FL)Role: adjusterRegion: FL",
    "Adjuster (TX)Role: adjusterRegion: TX",
    "Claims Supervisor (FL)Role: claims-supervisorRegion: FL",
    "AnalystRole: analystRegion: FL",
    "AdminRole: adminRegion: FL",
  ]);
  expect(
    screen.getByText(
      "An imitation with sample data: it proves nothing about the real APIs. Switching reloads this tab.",
    ),
  ).toBeDefined();
});

// The current row must be plain to see, and choosing it again would reload for nothing.
test.each([
  ["adjuster-tx", "Adjuster (TX)"],
  [null, "Myself (Developer)"],
  // One that was removed from the file, or typed by hand.
  ["nobody", "Myself (Developer)"],
])("with %p stored, only %p is marked, and it can't be clicked", async (storedId, name) => {
  await openPanelAs(storedId);

  expect(currentRows()).toEqual([expect.stringContaining(name)]);
  const disabled = rows().filter((row) => row.hasAttribute("disabled"));
  expect(disabled.map((row) => row.textContent ?? "")).toEqual(currentRows());
});

// The sign-in page stays beside the panel, which mustn't name a Persona that is gone.
test("a forgotten Persona is no longer the current one", async () => {
  sessionStorage.setItem("persona", "analyst");
  const personaSwitch = createPersonaSwitch({ ownName: "Developer" });
  await openPanel(personaSwitch);

  act(() => {
    personaSwitch.forget();
  });

  expect(currentRows()).toEqual([expect.stringContaining("Myself")]);
  expect(sessionStorage).toHaveLength(0);
});

// Where nobody can switch there is nothing to show.
test("without a way to switch there is no Persona section", async () => {
  await openPanel(null);

  expect(screen.getByRole("button", { name: "Build & environment" })).toBeDefined();
  expect(screen.queryByRole("button", { name: "Persona" })).toBeNull();
});
