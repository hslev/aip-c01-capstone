// PROTOTYPE (throwaway) · Variant A "Side-by-side": two doors on one page, then
// a review with the document always visible beside a grouped field list.
import { cn } from "cn";
import { AlertTriangle, Check, Copy, Pencil } from "lucide-react";
import { useState } from "react";

import { Button } from "@/shared/ui/button";

import { ProofOfLossPage } from "./document";
import { CLAIM_ID, display, FILE_NAME } from "./fixtures";
import type { FieldState, Sim } from "./use-ingest-sim";
import {
  ConfidencePill,
  Dropzone,
  LIFECYCLE,
  LifecycleBadge,
  OpenFormFields,
  ValueEditor,
} from "./widgets";

export const NAME = "Side-by-side";

export function VariantA({ sim }: { sim: Sim }) {
  switch (sim.stage) {
    case "start":
      return <Start sim={sim} />;
    case "opened":
    case "uploading":
    case "extracting":
      return <Progress sim={sim} />;
    case "review":
      return <Review sim={sim} />;
    case "reviewed":
      return <Done sim={sim} />;
    default:
      return sim.stage satisfies never;
  }
}

function Start({ sim }: { sim: Sim }) {
  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">Open a Claim</h1>
      <div className="grid grid-cols-2 gap-6">
        <div className="flex flex-col gap-4 rounded-xl border p-5">
          <h2 className="font-medium">Enter the details</h2>
          <OpenFormFields />
          <p className="text-xs text-muted-foreground">You'll attach the Proof of Loss next.</p>
          <Button onClick={sim.openByForm}>Open Claim</Button>
        </div>
        <div className="flex flex-col gap-4 rounded-xl border p-5">
          <h2 className="font-medium">…or start from the document</h2>
          <Dropzone onDrop={sim.upload} />
          <p className="text-xs text-muted-foreground">
            We read the fields for you. Anything we can't read stays blank for your review.
          </p>
        </div>
      </div>
    </section>
  );
}

function Stepper({ sim }: { sim: Sim }) {
  const idx = LIFECYCLE.findIndex((s) => s.key.includes(sim.stage));
  return (
    <ol className="flex items-center gap-2 text-sm">
      {LIFECYCLE.map((s, i) => (
        <li key={s.label} className="flex items-center gap-2">
          <span
            className={cn(
              "flex size-6 items-center justify-center rounded-full border text-xs",
              i < idx && "border-emerald-600 bg-emerald-600 text-white",
              i === idx && "border-sky-600 text-sky-700 ring-2 ring-sky-200",
            )}
          >
            {i < idx ? <Check className="size-3" /> : i + 1}
          </span>
          <span className={cn(i === idx ? "font-medium" : "text-muted-foreground")}>{s.label}</span>
          {i < LIFECYCLE.length - 1 && <span className="w-8 border-t" />}
        </li>
      ))}
    </ol>
  );
}

function Progress({ sim }: { sim: Sim }) {
  return (
    <section className="flex flex-col gap-6">
      <Header sim={sim} />
      <Stepper sim={sim} />
      {sim.stage === "opened" ? (
        <div className="flex flex-col gap-3">
          <p>Claim opened from your form. Attach its Proof of Loss to start extraction.</p>
          <Dropzone onDrop={sim.upload} label="Attach the Proof of Loss" />
        </div>
      ) : (
        <div className="grid grid-cols-[200px_1fr] items-center gap-6 rounded-xl border p-5">
          <ProofOfLossPage extraction={null} className="opacity-60" />
          <div className="flex flex-col gap-3">
            <p className="font-medium">{FILE_NAME}</p>
            {sim.stage === "uploading" ? (
              <>
                <div className="h-2 w-full overflow-hidden rounded bg-neutral-200">
                  <div
                    className="h-full bg-sky-600 transition-all"
                    style={{ width: `${sim.uploadPct}%` }}
                  />
                </div>
                <p className="text-sm text-muted-foreground">Uploading… {sim.uploadPct}%</p>
              </>
            ) : (
              <>
                <div className="h-2 w-full overflow-hidden rounded bg-sky-100">
                  <div className="h-full w-1/3 animate-pulse bg-sky-500" />
                </div>
                <p className="text-sm text-muted-foreground">
                  Reading the fields and redacting PII. This usually takes under a minute; you can
                  leave this page.
                </p>
              </>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

function Header({ sim }: { sim: Sim }) {
  return (
    <div className="flex items-center gap-3">
      <h1 className="font-mono text-xl font-semibold">{CLAIM_ID}</h1>
      <LifecycleBadge stage={sim.stage} />
      <span className="text-sm text-muted-foreground">
        opened by {sim.openedVia === "form" ? "form" : "upload"} · assigned to you
      </span>
    </div>
  );
}

function Review({ sim }: { sim: Sim }) {
  const [focus, setFocus] = useState<string | null>(null);
  const groups = ["Identity", "Loss", "Money", "Attestation"] as const;
  return (
    <section className="flex flex-col gap-4">
      <Header sim={sim} />
      <Banners sim={sim} />
      <div className="grid grid-cols-[minmax(0,5fr)_minmax(0,6fr)] gap-6">
        <div className="sticky top-4 self-start">
          <ProofOfLossPage
            extraction={sim.scenario.extraction}
            highlight={focus}
            onPick={setFocus}
            unreadable={sim.scenario.failure !== null}
          />
          <p className="mt-2 text-xs text-muted-foreground">
            Click a box on the page to jump to its field.
          </p>
        </div>
        <div className="flex flex-col gap-5">
          {groups.map((g) => (
            <div key={g}>
              <h3 className="mb-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                {g}
              </h3>
              <div className="divide-y rounded-lg border">
                {sim.fields
                  .filter((f) => f.def.group === g)
                  .map((f) => (
                    <FieldRow
                      key={f.def.key}
                      f={f}
                      sim={sim}
                      active={focus === f.def.key}
                      onFocus={() => setFocus(f.def.key)}
                    />
                  ))}
              </div>
            </div>
          ))}
        </div>
      </div>
      <SubmitBar sim={sim} />
    </section>
  );
}

function Banners({ sim }: { sim: Sim }) {
  return (
    <div className="flex flex-col gap-2">
      {sim.scenario.failure && (
        <div
          role="alert"
          className="flex items-center justify-between rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-900"
        >
          <span>
            <b>Extraction failed.</b> {sim.scenario.failure} Type the fields by hand, or re-upload.
          </span>
          <Button size="sm" variant="outline" onClick={sim.upload}>
            Re-upload
          </Button>
        </div>
      )}
      {sim.scenario.duplicate && (
        <label className="flex items-center gap-3 rounded-lg border border-violet-300 bg-violet-50 p-3 text-sm text-violet-950">
          <Copy className="size-4" />
          <span className="flex-1">
            <b>Likely Duplicate:</b> <a className="underline">{sim.scenario.duplicate.claimId}</a>{" "}
            has the same policy number and date of loss (opened {sim.scenario.duplicate.opened} by{" "}
            {sim.scenario.duplicate.adjuster}).
          </span>
          <input
            type="checkbox"
            checked={sim.dupAck}
            onChange={(e) => sim.setDupAck(e.target.checked)}
          />
          Acknowledged
        </label>
      )}
      {sim.warnings.map((w) => (
        <div
          key={w}
          className="flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 p-2 text-sm text-amber-950"
        >
          <AlertTriangle className="size-4" /> {w}{" "}
          <span className="text-amber-700">(doesn't block submit)</span>
        </div>
      ))}
    </div>
  );
}

function FieldRow({
  f,
  sim,
  active,
  onFocus,
}: {
  f: FieldState;
  sim: Sim;
  active: boolean;
  onFocus: () => void;
}) {
  const [editing, setEditing] = useState(f.decision.status === "corrected");
  const done = f.decision.status !== "pending";
  return (
    <div
      onFocusCapture={onFocus}
      onMouseEnter={onFocus}
      className={cn(
        "grid grid-cols-[9rem_1fr_auto_auto] items-center gap-3 px-3 py-2 text-sm",
        active && "bg-amber-50",
        f.needsAttention && !done && "border-l-4 border-l-amber-400",
        done && "bg-emerald-50/40",
      )}
    >
      <div className="flex flex-col">
        <span className="font-medium">
          {f.def.label}
          {f.def.required && <span className="text-red-600">*</span>}
        </span>
        {f.extraction && f.extraction.raw !== display(f.def, f.extraction.value) && (
          <span
            className="truncate font-mono text-[11px] text-muted-foreground"
            title="Raw text on the page"
          >
            raw: {f.extraction.raw}
          </span>
        )}
      </div>
      <div className="flex flex-col gap-1">
        {editing ? (
          <ValueEditor
            def={f.def}
            value={f.decision.value}
            onChange={(v) => sim.decide(f.def.key, { status: "corrected", value: v })}
          />
        ) : (
          <span className={cn(f.decision.value === "" && "text-red-600 italic")}>
            {f.decision.value === ""
              ? f.extraction
                ? "couldn't parse"
                : "blank"
              : display(f.def, f.decision.value)}
          </span>
        )}
        {f.mismatch && (
          <span className="flex items-center gap-1 text-xs text-violet-800">
            ≠ you entered <b>{f.formValue}</b>
            <button
              type="button"
              className="underline"
              onClick={() =>
                sim.decide(f.def.key, { status: "corrected", value: f.formValue ?? "" })
              }
            >
              use mine
            </button>
          </span>
        )}
      </div>
      <ConfidencePill confidence={f.extraction?.confidence ?? null} low={f.lowConfidence} />
      <div className="flex gap-1">
        <Button
          size="icon-sm"
          variant={f.decision.status === "accepted" ? "default" : "outline"}
          aria-label={`Accept ${f.def.label}`}
          onClick={() => {
            setEditing(false);
            sim.decide(f.def.key, { status: "accepted", value: f.decision.value });
          }}
        >
          <Check />
        </Button>
        <Button
          size="icon-sm"
          variant={f.decision.status === "corrected" ? "default" : "outline"}
          aria-label={`Correct ${f.def.label}`}
          onClick={() => setEditing(true)}
        >
          <Pencil />
        </Button>
      </div>
    </div>
  );
}

function SubmitBar({ sim }: { sim: Sim }) {
  const blank = sim.fields.filter((f) => f.blankRequired).length;
  return (
    <div className="sticky bottom-14 z-40 flex items-center gap-4 rounded-xl border bg-white/95 px-5 py-3 shadow-lg backdrop-blur">
      <div className="h-2 w-48 overflow-hidden rounded bg-neutral-200">
        <div
          className="h-full bg-emerald-600"
          style={{ width: `${(sim.reviewed / sim.fields.length) * 100}%` }}
        />
      </div>
      <span className="text-sm">
        {sim.reviewed} of {sim.fields.length} reviewed
        {blank > 0 && <span className="text-red-600"> · {blank} required blank</span>}
      </span>
      <Button size="sm" variant="ghost" onClick={() => sim.acceptWhere((f) => !f.needsAttention)}>
        Accept all not flagged
      </Button>
      <div className="flex-1 text-right text-xs text-red-700">{sim.submitErrors.join(" ")}</div>
      <Button onClick={sim.submit}>Submit review</Button>
    </div>
  );
}

function Done({ sim }: { sim: Sim }) {
  const corrected = sim.fields.filter((f) => f.decision.status === "corrected").length;
  return (
    <section className="flex flex-col gap-4">
      <Header sim={sim} />
      <Stepper sim={sim} />
      <p>
        Review submitted: {sim.fields.length - corrected} accepted, {corrected} corrected. Originals
        are kept beside your corrections.
      </p>
    </section>
  );
}
