import { type ComponentType, lazy, Suspense, useState } from "react";

import type { AppConfig } from "@/shared/config";

import { devPanelEnabled } from "./dev-panel-enabled";
import { assertUniqueToolIds, type DevTool } from "./dev-tool";

export type DevPanelGateProps = {
  config: AppConfig;
  // main.tsx passes a dynamic import of the root dev-tools.ts, so shared/
  // never imports the root file or a feature; tests pass a list directly.
  loadTools: () => Promise<DevTool[]>;
};

// The shell and the tools are their own Vite chunks, requested together the
// first time an enabled gate renders, so prod neither renders nor downloads
// them. `lazy` needs a default export, which the codebase bans, so the named
// export is re-wrapped here, with the loaded tools bound in.
function lazyShell(loadTools: () => Promise<DevTool[]>) {
  return lazy(async (): Promise<{ default: ComponentType<{ config: AppConfig }> }> => {
    const [{ DevPanelShell }, tools] = await Promise.all([
      import("./dev-panel-shell"),
      loadTools(),
    ]);
    assertUniqueToolIds(tools);
    return {
      default: function LoadedDevPanelShell({ config }: { config: AppConfig }) {
        return <DevPanelShell config={config} tools={tools} />;
      },
    };
  });
}

// Rendered beside the router in main.tsx, so nothing inside the Dev Panel can
// use router hooks or <Link>.
export function DevPanelGate({ config, loadTools }: DevPanelGateProps) {
  // Creating the lazy component loads nothing; only rendering it does.
  const [DevPanelShell] = useState(() => lazyShell(loadTools));
  if (!devPanelEnabled(config)) {
    return null;
  }
  return (
    <Suspense fallback={null}>
      <DevPanelShell config={config} />
    </Suspense>
  );
}
