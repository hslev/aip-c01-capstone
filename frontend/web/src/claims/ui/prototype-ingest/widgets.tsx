// PROTOTYPE (throwaway): small pieces the variants share. Layouts are not shared.
import { cn } from "cn";
import { FileUp } from "lucide-react";

import type { FieldDef } from "./fixtures";
import type { Stage } from "./use-ingest-sim";

export function ConfidencePill({ confidence, low }: { confidence: number | null; low: boolean }) {
  if (confidence === null)
    return (
      <span className="rounded bg-neutral-200 px-1.5 py-0.5 text-xs text-neutral-600">
        not read
      </span>
    );
  return (
    <span
      title="BDA confidence (uncalibrated, display only)"
      className={cn(
        "rounded px-1.5 py-0.5 font-mono text-xs tabular-nums",
        low
          ? "bg-amber-100 text-amber-900 ring-1 ring-amber-400"
          : "bg-emerald-50 text-emerald-800",
      )}
    >
      {Math.round(confidence * 100)}%
    </span>
  );
}

export function ValueEditor({
  def,
  value,
  onChange,
  className,
}: {
  def: FieldDef;
  value: string;
  onChange: (v: string) => void;
  className?: string;
}) {
  const base = cn(
    "h-8 w-full rounded-md border bg-background px-2 text-sm",
    value === "" && def.required && "border-red-500 bg-red-50",
    className,
  );
  if (def.kind === "enum")
    return (
      <select
        aria-label={def.label}
        className={base}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">—</option>
        {def.options?.map((o) => (
          <option key={o}>{o}</option>
        ))}
      </select>
    );
  if (def.kind === "bool")
    return (
      <select
        aria-label={def.label}
        className={base}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">—</option>
        <option value="true">Yes</option>
        <option value="false">No</option>
      </select>
    );
  return (
    <input
      aria-label={def.label}
      className={base}
      type={def.kind === "date" ? "date" : "text"}
      inputMode={def.kind === "money" ? "decimal" : undefined}
      value={value}
      placeholder={def.required ? "required" : ""}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export function OpenFormFields({ compact = false }: { compact?: boolean }) {
  return (
    <div className={cn("grid gap-3", compact ? "grid-cols-3" : "grid-cols-1")}>
      <label className="flex flex-col gap-1 text-sm">
        Policy number
        <input className="h-9 rounded-md border px-2 font-mono" defaultValue="FL04821937" />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        Date of loss
        <input type="date" className="h-9 rounded-md border px-2" defaultValue="2026-08-29" />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        Region
        <select className="h-9 rounded-md border px-2" defaultValue="LA">
          <option>LA</option>
          <option>MS</option>
          <option>TX</option>
          <option>FL</option>
          <option>PR</option>
        </select>
      </label>
    </div>
  );
}

export function Dropzone({
  onDrop,
  big = false,
  label,
}: {
  onDrop: () => void;
  big?: boolean;
  label?: string;
}) {
  return (
    <button
      type="button"
      onClick={onDrop}
      className={cn(
        "flex w-full flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-neutral-300 text-neutral-600 transition hover:border-sky-500 hover:bg-sky-50",
        big ? "h-72" : "h-44",
      )}
    >
      <FileUp className={big ? "size-10" : "size-6"} />
      <span className={big ? "text-lg font-medium" : "font-medium"}>
        {label ?? "Drop a Proof of Loss PDF"}
      </span>
      <span className="text-xs">
        or click to choose · PDF, up to 20 MB · fake upload in the prototype
      </span>
    </button>
  );
}

const STATE_LABEL: Record<Stage, string> = {
  start: "—",
  opened: "Opened",
  uploading: "Opened",
  extracting: "Extracting",
  review: "Awaiting Review",
  reviewed: "Reviewed",
};

export function LifecycleBadge({ stage }: { stage: Stage }) {
  return (
    <span
      className={cn(
        "rounded-full px-2 py-0.5 text-xs font-medium",
        stage === "extracting" && "animate-pulse bg-sky-100 text-sky-800",
        stage === "review" && "bg-amber-100 text-amber-900",
        stage === "reviewed" && "bg-emerald-100 text-emerald-800",
        (stage === "opened" || stage === "uploading" || stage === "start") &&
          "bg-neutral-100 text-neutral-700",
      )}
    >
      {STATE_LABEL[stage]}
    </span>
  );
}

export const LIFECYCLE: readonly { key: Stage[]; label: string }[] = [
  { key: ["opened", "uploading"], label: "Opened" },
  { key: ["extracting"], label: "Extracting" },
  { key: ["review"], label: "Awaiting Review" },
  { key: ["reviewed"], label: "Reviewed" },
];
