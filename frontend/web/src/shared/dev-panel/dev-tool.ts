import type { LucideIcon } from "lucide-react";
import type { ComponentType } from "react";

// The contract every Dev Panel section plugs into. Tools are listed in the
// root dev-tools.ts, which the gate loads lazily together with the shell.
export type DevTool = {
  // Stable key: the React key and, later, the namespace of the tool's settings.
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
};

// A duplicate id would share a React key and a settings namespace, so it
// fails startup loudly instead. Runs only where the Dev Panel is enabled.
export function assertUniqueToolIds(tools: readonly DevTool[]): void {
  const seen = new Set<string>();
  for (const { id } of tools) {
    if (seen.has(id)) {
      throw new Error(`two Dev Tools share the id "${id}"`);
    }
    seen.add(id);
  }
}
