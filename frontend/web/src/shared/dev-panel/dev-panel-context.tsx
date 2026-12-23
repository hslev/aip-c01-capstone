import { createContext, type ReactNode, use } from "react";

import type { AppConfig } from "@/shared/config";

// What the shell hands every Dev Tool, so no tool re-fetches /config.json.
// Only the mounted shell provides this context, so its presence is what lets
// Dev Settings touch storage: outside it (as in prod) they never do.
export type DevPanelContextValue = { config: AppConfig };

const DevPanelContext = createContext<DevPanelContextValue | null>(null);

export function DevPanelProvider({
  value,
  children,
}: {
  value: DevPanelContextValue;
  children: ReactNode;
}) {
  return <DevPanelContext value={value}>{children}</DevPanelContext>;
}

// For Dev Tool components; they only ever render inside the shell.
export function useDevPanel(): DevPanelContextValue {
  const value = use(DevPanelContext);
  if (value === null) {
    throw new Error("useDevPanel must be used inside the Dev Panel shell");
  }
  return value;
}

// For Dev Settings, which may render anywhere: false outside the shell.
export function useDevPanelEnabled(): boolean {
  return use(DevPanelContext) !== null;
}
