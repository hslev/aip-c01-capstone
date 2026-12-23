// PROTOTYPE (throwaway) · Variant B "Guided queue": drop-first start, a
// full-page timeline while extracting, then one field at a time (flagged
// first) with a zoomed crop of its source, and a summary step to submit.
import { cn } from "cn";
import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/shared/ui/button";

import { SourceCrop } from "./document";
import { CLAIM_ID, display, FILE_NAME } from "./fixtures";
import type { FieldState, Sim } from "./use-ingest-sim";
import { ConfidencePill, Dropzone, LIFECYCLE, OpenFormFields, ValueEditor } from "./widgets";

export const NAME = "Guided queue";

export function VariantB({ sim }: { sim: Sim }) {
  switch (sim.stage) {
    case "start":
      return <Start sim={sim} />;
    case "opened":
    case "uploading":
    case "extracting":
    case "reviewed":
      return <Timeline sim={sim} />;
    case "review":
      return <Queue sim={sim} />;
    default:
      return sim.stage satisfies never;
  }
}

function Start({ sim }: { sim: Sim }) {
  const [form, setForm] = useState(false);
  return (
    <section className="mx-auto flex max-w-2xl flex-col items-center gap-5 pt-8 text-center">
      <h1 className="text-3xl font-semibold">New Claim</h1>
      <Dropzone big onDrop={sim.upload} />
      {form ? (
        <div className="flex w-full flex-col gap-3 rounded-xl border p-4 text-left">
          <OpenFormFields compact />
          <Button onClick={sim.openByForm}>Open without a document</Button>
        </div>
      ) : (
        <button
          type="button"
          className="text-sm text-sky-700 underline"
          onClick={() => setForm(true)}
        >
          No document yet? Enter the policy number, date of loss and Region instead
        </button>
      )}
    </section>
  );
}

function Timeline({ sim }: { sim: Sim }) {
  const idx = LIFECYCLE.findIndex((s) => s.key.includes(sim.stage));
  const detail: Record<string, string> = {
    Opened:
      sim.stage === "opened"
        ? "Waiting for the Proof of Loss."
        : `${FILE_NAME} · ${sim.uploadPct}% uploaded`,
    Extracting: "Reading 21 fields, redacting PII…",
    "Awaiting Review": "Your turn.",
    Reviewed: `Submitted · ${sim.fields.filter((f) => f.decision.status === "corrected").length} corrected`,
  };
  return (
    <section className="mx-auto flex max-w-md flex-col gap-6 pt-8">
      <h1 className="font-mono text-2xl font-semibold">{CLAIM_ID}</h1>
      <ol className="relative flex flex-col gap-8 border-l-2 pl-6">
        {LIFECYCLE.map((s, i) => (
          <li key={s.label} className="relative">
            <span
              className={cn(
                "absolute top-0.5 -left-[33px] size-4 rounded-full border-2 bg-white",
                i < idx && "border-emerald-600 bg-emerald-600",
                i === idx && "animate-pulse border-sky-600 bg-sky-200",
              )}
            />
            <p className={cn("font-medium", i > idx && "text-muted-foreground")}>{s.label}</p>
            {i <= idx && <p className="text-sm text-muted-foreground">{detail[s.label]}</p>}
            {i === idx && sim.stage === "opened" && (
              <div className="mt-3">
                <Dropzone onDrop={sim.upload} label="Attach the Proof of Loss" />
              </div>
            )}
          </li>
        ))}
      </ol>
      {sim.stage === "extracting" && (
        <p className="text-xs text-muted-foreground">
          We'll notify you when it's ready to review. You can close this tab.
        </p>
      )}
    </section>
  );
}

function order(fields: readonly FieldState[]) {
  return [...fields.filter((f) => f.needsAttention), ...fields.filter((f) => !f.needsAttention)];
}

function Queue({ sim }: { sim: Sim }) {
  // The order is fixed on entry, so a field doesn't jump while you fix it.
  const [keys] = useState(() => order(sim.fields).map((f) => f.def.key));
  const [i, setI] = useState(0);
  const flagged = sim.fields.filter((f) => f.needsAttention).length;
  const atSummary = i >= keys.length;
  const f = sim.fields.find((x) => x.def.key === keys[i]);

  return (
    <section className="flex flex-col gap-5">
      <div className="flex items-center gap-3">
        <h1 className="font-mono text-xl font-semibold">{CLAIM_ID}</h1>
        <span className="text-sm text-muted-foreground">
          {atSummary ? "Summary" : `Field ${i + 1} of ${keys.length}`} · {flagged} flagged first
        </span>
      </div>
      <div className="flex gap-0.5">
        {keys.map((k, j) => {
          const s = sim.fields.find((x) => x.def.key === k);
          return (
            <button
              key={k}
              type="button"
              aria-label={`Go to ${s?.def.label ?? k}`}
              onClick={() => setI(j)}
              className={cn(
                "h-2 flex-1 rounded-sm",
                s?.decision.status === "pending"
                  ? s.needsAttention
                    ? "bg-amber-300"
                    : "bg-neutral-200"
                  : "bg-emerald-500",
                j === i && "outline-2 outline-offset-1 outline-sky-600",
              )}
            />
          );
        })}
        <button
          type="button"
          aria-label="Summary"
          onClick={() => setI(keys.length)}
          className={cn(
            "h-2 w-6 rounded-sm bg-neutral-800",
            atSummary && "outline-2 outline-offset-1 outline-sky-600",
          )}
        />
      </div>
      {sim.scenario.failure && (
        <p role="alert" className="rounded-md bg-red-50 p-2 text-sm text-red-900">
          <b>Extraction failed.</b> {sim.scenario.failure}{" "}
          <button type="button" className="underline" onClick={sim.upload}>
            Re-upload
          </button>{" "}
          or type each field.
        </p>
      )}
      {atSummary || !f ? (
        <Summary sim={sim} back={() => setI(keys.length - 1)} jump={(k) => setI(keys.indexOf(k))} />
      ) : (
        <Card
          key={f.def.key}
          f={f}
          sim={sim}
          next={() => setI(i + 1)}
          prev={() => setI(Math.max(0, i - 1))}
        />
      )}
    </section>
  );
}

function Card({
  f,
  sim,
  next,
  prev,
}: {
  f: FieldState;
  sim: Sim;
  next: () => void;
  prev: () => void;
}) {
  const [value, setValue] = useState(f.decision.value);
  const changed = value !== (f.extraction?.value ?? f.formValue ?? "");
  const commit = () => {
    sim.decide(f.def.key, { status: changed ? "corrected" : "accepted", value });
    next();
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Enter" && !(e.target instanceof HTMLSelectElement)) commit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  return (
    <div className="grid grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-6">
      <div className="flex flex-col gap-2">
        <SourceCrop
          extraction={sim.scenario.extraction}
          fieldKey={f.def.key}
          unreadable={sim.scenario.failure !== null}
        />
        <p className="text-xs text-muted-foreground">
          Source region on page 1, zoomed. Raw text: “{f.extraction?.raw ?? "—"}”
        </p>
      </div>
      <div className="flex flex-col gap-4 rounded-xl border p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">
            {f.def.label}
            {f.def.required && <span className="text-red-600">*</span>}
          </h2>
          <ConfidencePill confidence={f.extraction?.confidence ?? null} low={f.lowConfidence} />
        </div>
        {f.needsAttention && (
          <ul className="list-disc pl-5 text-sm text-amber-900">
            {f.lowConfidence && <li>Low confidence: check it against the page.</li>}
            {f.extraction?.value === "" && (
              <li>We read “{f.extraction.raw}” but couldn't parse it.</li>
            )}
            {f.extraction === null && <li>Not found on the page.</li>}
            {f.blankRequired && <li>Required to submit.</li>}
            {f.mismatch && (
              <li className="text-violet-900">
                You entered <b>{f.formValue}</b>; the document says <b>{f.extraction?.value}</b>.{" "}
                <button
                  type="button"
                  className="underline"
                  onClick={() => setValue(f.formValue ?? "")}
                >
                  Use mine
                </button>
              </li>
            )}
          </ul>
        )}
        <ValueEditor def={f.def} value={value} onChange={setValue} className="h-11 text-base" />
        <div className="flex gap-2">
          <Button variant="outline" onClick={prev} aria-label="Previous field">
            <ArrowLeft />
          </Button>
          <Button className="flex-1" onClick={commit}>
            {changed ? "Save correction" : "Accept"}{" "}
            <kbd className="ml-2 rounded bg-white/20 px-1 text-xs">Enter</kbd>
          </Button>
          <Button variant="outline" onClick={next} aria-label="Skip">
            <ArrowRight />
          </Button>
        </div>
      </div>
    </div>
  );
}

function Summary({ sim, back, jump }: { sim: Sim; back: () => void; jump: (key: string) => void }) {
  const pending = sim.fields.filter((f) => f.decision.status === "pending");
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-4">
      <h2 className="text-lg font-semibold">Ready to submit?</h2>
      {pending.length > 0 && (
        <div className="rounded-md border p-3 text-sm">
          {pending.length} not yet reviewed:{" "}
          {pending.map((f) => (
            <button
              key={f.def.key}
              type="button"
              className="mr-2 underline"
              onClick={() => jump(f.def.key)}
            >
              {f.def.label}
            </button>
          ))}
          <Button
            size="sm"
            variant="outline"
            className="ml-2"
            onClick={() => sim.acceptWhere((x) => !x.needsAttention)}
          >
            Accept the unflagged ones
          </Button>
        </div>
      )}
      {sim.warnings.map((w) => (
        <p key={w} className="rounded-md bg-amber-50 p-2 text-sm text-amber-950">
          ⚠ {w}
        </p>
      ))}
      {sim.scenario.duplicate && (
        <label className="flex items-center gap-2 rounded-md bg-violet-50 p-3 text-sm text-violet-950">
          <input
            type="checkbox"
            checked={sim.dupAck}
            onChange={(e) => sim.setDupAck(e.target.checked)}
          />
          I've seen the Likely Duplicate <u>{sim.scenario.duplicate.claimId}</u> (same policy and
          date of loss).
        </label>
      )}
      <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm">
        {sim.fields.map((f) => (
          <div key={f.def.key} className="flex justify-between border-b py-1">
            <dt className="text-muted-foreground">{f.def.label}</dt>
            <dd className={cn(f.decision.status === "corrected" && "font-medium text-sky-800")}>
              {display(f.def, f.decision.value) || "—"}{" "}
              {f.decision.status !== "pending" && <Check className="inline size-3" />}
            </dd>
          </div>
        ))}
      </dl>
      {sim.submitErrors.length > 0 && (
        <p className="text-sm text-red-700">{sim.submitErrors.join(" ")}</p>
      )}
      <div className="flex gap-2">
        <Button variant="outline" onClick={back}>
          Back
        </Button>
        <Button className="flex-1" onClick={sim.submit}>
          Submit review
        </Button>
      </div>
    </div>
  );
}
