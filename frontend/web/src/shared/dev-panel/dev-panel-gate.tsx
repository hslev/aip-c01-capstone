import { lazy, Suspense } from "react";

import type { AppConfig } from "@/shared/config";

import { devPanelEnabled } from "./dev-panel-enabled";

// The shell is its own Vite chunk: only an enabled gate ever requests it, so
// prod neither renders nor downloads the Dev Panel. `lazy` needs a default
// export, which the codebase bans, so the named export is re-wrapped here.
const DevPanelShell = lazy(() =>
  import("./dev-panel-shell").then((m) => ({ default: m.DevPanelShell })),
);

export type DevPanelGateProps = { config: AppConfig };

// Rendered beside the router in main.tsx, so nothing inside the Dev Panel can
// use router hooks or <Link>.
export function DevPanelGate({ config }: DevPanelGateProps) {
  if (!devPanelEnabled(config)) {
    return null;
  }
  return (
    <Suspense fallback={null}>
      <DevPanelShell config={config} />
    </Suspense>
  );
}
