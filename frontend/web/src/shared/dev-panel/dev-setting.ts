import { useState } from "react";
import type { z } from "zod";

import { useDevPanelEnabled } from "./dev-panel-context";
import { DEV_PANEL_NAMESPACE } from "./dev-tool";

export type DevSettingOptions<T> = {
  // The Dev Tool's id, which namespaces its settings.
  toolId: string;
  key: string;
  // Parses every read, so a stale or hand-edited value never reaches the tool.
  schema: z.ZodType<T>;
  // Returned when nothing valid is stored, and always outside the shell.
  defaultValue: T;
};

function storageKey(toolId: string, key: string): string {
  return `${DEV_PANEL_NAMESPACE}:${toolId}:${key}`;
}

function readStored<T>({ toolId, key, schema, defaultValue }: DevSettingOptions<T>): T {
  const raw = localStorage.getItem(storageKey(toolId, key));
  if (raw === null) {
    return defaultValue;
  }
  let stored: unknown;
  try {
    stored = JSON.parse(raw);
  } catch {
    return defaultValue;
  }
  const parsed = schema.safeParse(stored);
  return parsed.success ? parsed.data : defaultValue;
}

// Dev Settings: the one way a Dev Tool keeps per-browser state across reloads,
// in localStorage under `dev-panel:<toolId>:<key>`. It never checks the
// environment: outside the shell's context (prod never mounts the shell) it
// returns the default and never touches storage.
export function useDevSetting<T>(options: DevSettingOptions<T>): [T, (value: T) => void] {
  const enabled = useDevPanelEnabled();
  const [value, setValue] = useState(() => (enabled ? readStored(options) : options.defaultValue));
  if (!enabled) {
    return [options.defaultValue, () => {}];
  }
  return [
    value,
    (next: T) => {
      localStorage.setItem(storageKey(options.toolId, options.key), JSON.stringify(next));
      setValue(next);
    },
  ];
}
