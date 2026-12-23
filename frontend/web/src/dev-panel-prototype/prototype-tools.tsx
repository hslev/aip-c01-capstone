// PROTOTYPE (#79, #85), throwaway. Placeholder Dev Tools, so the navigation is
// judged with more than one tool. Nothing here touches a real backend.
import { cn } from "cn";
import { Database, Info, type LucideIcon, Palette, ShieldCheck } from "lucide-react";
import { Switch } from "radix-ui";
import { type ReactNode, useEffect, useState } from "react";

import { appMetadata, loadConfig } from "@/shared/config";

import { type Appearance, AppearanceTool } from "./prototype-appearance";

export type PrototypeTool = {
  id: string;
  title: string;
  icon: LucideIcon;
  render: () => ReactNode;
};

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid grid-cols-[7rem_1fr] gap-2 py-1 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="truncate font-mono text-xs leading-5" title={value}>
        {value}
      </dd>
    </div>
  );
}

function InfoTool() {
  const [apiUrl, setApiUrl] = useState("loading…");
  useEffect(() => {
    loadConfig().then(
      (config) => setApiUrl(config.apiUrl),
      () => setApiUrl("config failed to load"),
    );
  }, []);
  return (
    <dl className="divide-y">
      <Field label="Version" value={appMetadata.version} />
      <Field label="Commit" value={appMetadata.commitSha.slice(0, 12)} />
      <Field label="Built" value={appMetadata.buildTime} />
      {/* Not in AppConfigSchema yet (#81 decides its source): mocked. */}
      <Field label="Environment" value="local (mocked)" />
      <Field label="API" value={apiUrl} />
    </dl>
  );
}

function SwitchRow({
  label,
  hint,
  checked,
  onCheckedChange,
  disabled = false,
}: {
  label: string;
  hint: string;
  checked: boolean;
  onCheckedChange?: (value: boolean) => void;
  disabled?: boolean;
}) {
  const id = `proto-switch-${label.replaceAll(" ", "-")}`;
  return (
    <div className="flex items-start justify-between gap-4 py-2">
      <div>
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <p className="text-xs text-muted-foreground">{hint}</p>
      </div>
      <Switch.Root
        id={id}
        checked={checked}
        disabled={disabled}
        {...(onCheckedChange ? { onCheckedChange } : {})}
        className={cn(
          "peer inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-transparent shadow-xs transition-all outline-none disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:bg-primary data-[state=unchecked]:bg-input",
        )}
      >
        <Switch.Thumb className="pointer-events-none block size-4 rounded-full bg-background ring-0 transition-transform data-[state=checked]:translate-x-4 data-[state=unchecked]:translate-x-0" />
      </Switch.Root>
    </div>
  );
}

// Mock: the real switch is an AppConfig flag (ADR 0004); here it is memory only.
function GuardrailTool({
  documentDerived,
  setDocumentDerived,
}: {
  documentDerived: boolean;
  setDocumentDerived: (value: boolean) => void;
}) {
  return (
    <div className="divide-y">
      <SwitchRow
        label="Document-derived"
        hint="Extraction and summarisation over document text."
        checked={documentDerived}
        onCheckedChange={setDocumentDerived}
      />
      <SwitchRow
        label="User input"
        hint="Always on: the Refusal matrix eval depends on it."
        checked
        disabled
      />
    </div>
  );
}

function FakeApiTool() {
  return (
    <p className="text-sm text-muted-foreground">
      Placeholder for a fake / HTTP api toggle. Only the fake api exists today, so there is nothing
      to switch.
    </p>
  );
}

export function usePrototypeTools(appearance: Appearance) {
  const [documentDerived, setDocumentDerived] = useState(true);
  const tools: PrototypeTool[] = [
    { id: "info", title: "Build & environment", icon: Info, render: () => <InfoTool /> },
    {
      id: "appearance",
      title: "Appearance",
      icon: Palette,
      render: () => <AppearanceTool a={appearance} />,
    },
    {
      id: "guardrails",
      title: "Guardrails",
      icon: ShieldCheck,
      render: () => (
        <GuardrailTool documentDerived={documentDerived} setDocumentDerived={setDocumentDerived} />
      ),
    },
    { id: "api", title: "Api source", icon: Database, render: () => <FakeApiTool /> },
  ];
  return { tools, documentDerived };
}
