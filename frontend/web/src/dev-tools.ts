import type { DevTool } from "@/shared/dev-panel";
import { buildEnvironmentTool } from "@/shared/dev-panel/build-environment-tool";
import type { PersonaSwitch } from "@/shared/persona";
import { createPersonaTool } from "@/shared/persona/persona-tool";

// Every Dev Panel section, in display order. main.tsx imports this file only
// dynamically, through DevPanelGate's loadTools, so it lands in a lazy chunk
// with the shell. A feature adds its tool here from its index.ts export.
// Without a `personaSwitch` nobody can switch, so there is no Persona section.
export function createDevTools({
  personaSwitch,
}: {
  personaSwitch: PersonaSwitch | null;
}): DevTool[] {
  return [
    ...(personaSwitch === null ? [] : [createPersonaTool(personaSwitch)]),
    buildEnvironmentTool,
  ];
}
