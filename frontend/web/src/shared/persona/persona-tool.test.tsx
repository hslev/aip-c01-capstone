import { expect, test } from "bun:test";
import { act, fireEvent, screen, within } from "@testing-library/react";

import { createDevTools } from "@/dev-tools";
import { DevPanelGate } from "@/shared/dev-panel";
import { createPersonaSwitch, type PersonaSwitch } from "@/shared/persona";

import { testConfig } from "../../../test/config";
import { renderWithQueryClient } from "../../../test/render";

function renderPanel(personaSwitch: PersonaSwitch | null): Promise<HTMLElement> {
  renderWithQueryClient(
    <DevPanelGate
      config={testConfig({ environment: "local" })}
      loadTools={async () => createDevTools({ personaSwitch })}
    />,
  );
  return screen.findByRole("button", { name: /^Open Dev Panel/ });
}

async function openPanel(personaSwitch: PersonaSwitch | null): Promise<void> {
  fireEvent.click(await renderPanel(personaSwitch));
}

function openPanelAs(storedId: string | null): Promise<void> {
  if (storedId !== null) {
    sessionStorage.setItem("persona", storedId);
  }
  return openPanel(createPersonaSwitch({ ownName: "Developer" }));
}

function rows(): HTMLElement[] {
  const section = screen.getByRole("region", { name: "Persona" });
  return within(section)
    .getAllByRole("listitem")
    .map((item) => within(item).getByRole("button"));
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

// With the panel closed, the button is what says whose view this is.
test("the closed Dev Panel's button names the Persona until it is forgotten", async () => {
  sessionStorage.setItem("persona", "adjuster-tx");
  const personaSwitch = createPersonaSwitch({ ownName: "Developer" });
  const button = await renderPanel(personaSwitch);
  expect(button.textContent).toBe("Open Dev PanellocalAdjuster (TX)");

  act(() => {
    personaSwitch.forget();
  });

  expect(button.textContent).toBe("Open Dev PanellocalMyself");
});

// Several tabs side by side are told apart by their titles.
test("the tab's title starts with the Persona, and is unchanged as yourself", async () => {
  document.title = "AIP-C01 Capstone";
  sessionStorage.setItem("persona", "adjuster-tx");
  const personaSwitch = createPersonaSwitch({ ownName: "Developer" });
  await renderPanel(personaSwitch);
  expect(document.title).toBe("Adjuster (TX) · AIP-C01 Capstone");

  act(() => {
    personaSwitch.forget();
  });

  expect(document.title).toBe("AIP-C01 Capstone");
});

// Nobody should have to remember the colours. Escape must not cost them the panel too.
test("a legend explains the colours, and Escape closes it but not the panel", async () => {
  await openPanelAs(null);
  const info = screen.getByRole("button", { name: "What the colours mean" });
  expect(screen.queryByRole("dialog", { name: "What the colours mean" })).toBeNull();

  fireEvent.click(info);

  const legend = screen.getByRole("dialog", { name: "What the colours mean" });
  expect(
    within(legend)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual(["Myself: no staff role", "Adjuster", "Claims Supervisor", "Analyst", "Admin"]);

  fireEvent.keyDown(legend, { key: "Escape" });

  expect(screen.queryByRole("dialog", { name: "What the colours mean" })).toBeNull();
  expect(screen.getByRole("dialog", { name: "Dev Panel" })).toBeDefined();
});

// Where nobody can switch there is nothing to show.
test("without a way to switch there is no Persona section", async () => {
  await openPanel(null);

  expect(screen.getByRole("button", { name: "Build & environment" })).toBeDefined();
  expect(screen.queryByRole("button", { name: "Persona" })).toBeNull();
});
