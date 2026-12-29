import type { LucideIcon } from "lucide-react";
import type { ComponentType } from "react";

// What the Dev Panel's button shows instead of the version.
export type DevPanelButton = {
  // Shown on every screen width, so it must say everything that the colour does.
  label: string;
  // Tailwind classes for background and text, also on hover; the normal look without.
  className?: string;
};

// The contract every Dev Panel section plugs into. Tools are listed in the
// root dev-tools.ts, which the gate loads lazily together with the shell.
export type DevTool = {
  // Stable key: the React key and the namespace of the tool's Dev Settings.
  id: string;
  // The section heading.
  title: string;
  icon: LucideIcon;
  // Whether the section starts expanded.
  defaultOpen?: boolean;
  // The section content.
  Body: ComponentType;
  // Mounted all the time the Dev Panel is enabled, so it outlives the closed sheet.
  Overlay?: ComponentType;
  // Labels and colours the Dev Panel's button. The first tool in the list that has this wins.
  button?: {
    // null leaves the button as it is without a tool, with the version.
    current: () => DevPanelButton | null;
    // Calls back when `current` changes, until the function it returns is called.
    onChange: (listener: () => void) => () => void;
  };
};

// The Dev Panel's name, shared by the localStorage prefix of every Dev Setting
// and the Dev Panel's own settings namespace.
export const DEV_PANEL_NAMESPACE = "dev-panel";

// The Dev Panel's own Dev Settings namespace (e.g. its expanded sections),
// so no Dev Tool may take this id. Its keys read `dev-panel:dev-panel:<key>`
// on purpose: prefix, then the namespace, like any tool's.
export const PANEL_SETTINGS_ID = DEV_PANEL_NAMESPACE;

// A duplicate id would share a React key and a settings namespace, so it
// fails startup loudly instead, as does the reserved id. Runs only where the Dev Panel is enabled.
export function assertUniqueToolIds(tools: readonly DevTool[]): void {
  const seen = new Set<string>();
  for (const { id } of tools) {
    if (id === PANEL_SETTINGS_ID) {
      throw new Error(`the Dev Tool id "${id}" is reserved for the Dev Panel itself`);
    }
    if (seen.has(id)) {
      throw new Error(`two Dev Tools share the id "${id}"`);
    }
    seen.add(id);
  }
}
