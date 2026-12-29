import type { DevTool } from "@/shared/dev-panel";
import { buildEnvironmentTool } from "@/shared/dev-panel/build-environment-tool";
import { personaTool } from "@/shared/persona-prototype/variants";

// Every Dev Panel section, in display order. main.tsx imports this file only
// dynamically, through DevPanelGate's loadTools, so it lands in a lazy chunk
// with the shell. A feature adds its tool here from its index.ts export.
export const devTools: DevTool[] = [personaTool, buildEnvironmentTool];
