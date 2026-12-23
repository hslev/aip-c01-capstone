import { Info } from "lucide-react";

import { appMetadata } from "@/shared/config";

import { useDevPanel } from "./dev-panel-context";
import type { DevTool } from "./dev-tool";

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid grid-cols-[6rem_1fr] gap-2 py-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="truncate font-mono text-xs leading-5" title={value}>
        {value}
      </dd>
    </div>
  );
}

// Read-only: build metadata from the bundle, environment and api URL from the
// runtime config the shell already loaded.
function BuildEnvironmentBody() {
  const { config } = useDevPanel();
  return (
    <dl className="divide-y">
      <Field label="Version" value={appMetadata.version} />
      <Field label="Commit" value={appMetadata.commitSha} />
      <Field label="Build time" value={appMetadata.buildTime} />
      <Field label="Environment" value={config.environment} />
      <Field label="API URL" value={config.apiUrl} />
    </dl>
  );
}

export const buildEnvironmentTool: DevTool = {
  id: "build-environment",
  title: "Build & environment",
  icon: Info,
  defaultOpen: true,
  Body: BuildEnvironmentBody,
};
