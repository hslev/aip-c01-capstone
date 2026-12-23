// PROTOTYPE (throwaway) · Variant C "Worklist + table": the Claims list is
// home; "New Claim" is a dialog (Form | Upload tabs); progress is a live status
// in the list row; review is a dense table with a filter and bulk accept, and
// the document opens in a drawer only when asked for.
import { cn } from "cn";
import { FileText, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/shared/ui/button";

import { ProofOfLossPage } from "./document";
import { CLAIM_ID, display } from "./fixtures";
import type { FieldState, Sim } from "./use-ingest-sim";
import { ConfidencePill, Dropzone, LifecycleBadge, OpenFormFields, ValueEditor } from "./widgets";

export const NAME = "Worklist + table";

export function VariantC({ sim }: { sim: Sim }) {
  const [reviewOpen, setReviewOpen] = useState(sim.stage === "review");
  if (sim.stage === "review" && reviewOpen)
    return (
      <ReviewTable
        sim={sim}
        claimId={CLAIM_ID}
        nav={
          <button
            type="button"
            className="text-sm text-sky-700 underline"
            onClick={() => setReviewOpen(false)}
          >
            ← My Claims
          </button>
        }
      />
    );
  return <Worklist sim={sim} openReview={() => setReviewOpen(true)} />;
}

const OTHERS = [
  {
    id: "CLM-2026-00417",
    holder: "M. Alvarez",
    region: "LA",
    loss: "2026-08-29",
    stage: "reviewed" as const,
    age: "3 weeks",
  },
  {
    id: "CLM-2026-00498",
    holder: "D. Nguyen",
    region: "TX",
    loss: "2026-09-11",
    stage: "review" as const,
    age: "2 days",
  },
  {
    id: "CLM-2026-00511",
    holder: "R. Baptiste",
    region: "PR",
    loss: "2026-10-03",
    stage: "reviewed" as const,
    age: "6 days",
  },
];

function Worklist({ sim, openReview }: { sim: Sim; openReview: () => void }) {
  const [dialog, setDialog] = useState(false);
  const mine = sim.stage !== "start";
  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">My Claims</h1>
        <Button onClick={() => setDialog(true)}>New Claim</Button>
      </div>
      <table className="w-full text-sm">
        <thead className="border-b text-left text-xs text-muted-foreground uppercase">
          <tr>
            <th className="py-2">Claim</th>
            <th>Policyholder</th>
            <th>Region</th>
            <th>Date of loss</th>
            <th>State</th>
            <th>Age</th>
            <th />
          </tr>
        </thead>
        <tbody className="divide-y">
          {mine && (
            <tr className="bg-sky-50/50">
              <td className="py-2 font-mono">{CLAIM_ID}</td>
              <td>
                {sim.stage === "review" || sim.stage === "reviewed" ? "Maria T. Alvarez" : "—"}
              </td>
              <td>LA</td>
              <td>2026-08-29</td>
              <td>
                <LifecycleBadge stage={sim.stage} />
                {sim.stage === "uploading" && (
                  <span className="ml-2 text-xs">{sim.uploadPct}% uploaded</span>
                )}
              </td>
              <td>just now</td>
              <td className="text-right">
                {sim.stage === "review" && (
                  <Button size="sm" onClick={openReview}>
                    Review
                  </Button>
                )}
                {sim.stage === "opened" && (
                  <Button size="sm" variant="outline" onClick={sim.upload}>
                    Attach Proof of Loss
                  </Button>
                )}
              </td>
            </tr>
          )}
          {OTHERS.map((o) => (
            <tr key={o.id}>
              <td className="py-2 font-mono">{o.id}</td>
              <td>{o.holder}</td>
              <td>{o.region}</td>
              <td>{o.loss}</td>
              <td>
                <LifecycleBadge stage={o.stage} />
              </td>
              <td>{o.age}</td>
              <td />
            </tr>
          ))}
        </tbody>
      </table>
      {dialog && <NewClaimDialog sim={sim} close={() => setDialog(false)} />}
    </section>
  );
}

export function NewClaimDialog({ sim, close }: { sim: Sim; close: () => void }) {
  const [tab, setTab] = useState<"upload" | "form">("upload");
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div
        role="dialog"
        aria-label="New Claim"
        className="flex w-[34rem] flex-col gap-4 rounded-xl bg-white p-5 shadow-xl"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">New Claim</h2>
          <Button size="icon-sm" variant="ghost" aria-label="Close" onClick={close}>
            <X />
          </Button>
        </div>
        <div className="flex gap-1 rounded-lg bg-neutral-100 p-1 text-sm">
          {(["upload", "form"] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={cn(
                "flex-1 rounded-md py-1.5",
                tab === t && "bg-white font-medium shadow-sm",
              )}
            >
              {t === "upload" ? "From a Proof of Loss" : "From details"}
            </button>
          ))}
        </div>
        {tab === "upload" ? (
          <Dropzone
            onDrop={() => {
              sim.upload();
              close();
            }}
          />
        ) : (
          <>
            <OpenFormFields />
            <Button
              onClick={() => {
                sim.openByForm();
                close();
              }}
            >
              Open Claim
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

export function ReviewTable({
  sim,
  claimId,
  nav,
  trailing,
  compact = false,
  badge,
  reviewedFooter,
  stickyFooter = false,
  crumb = false,
}: {
  sim: Sim;
  claimId: string;
  nav?: React.ReactNode;
  trailing?: React.ReactNode;
  compact?: boolean;
  badge?: React.ReactNode;
  reviewedFooter?: React.ReactNode;
  stickyFooter?: boolean;
  // C1: the id is the breadcrumb's current item, so it is sized like the rest of it.
  crumb?: boolean;
}) {
  const [filter, setFilter] = useState<"attention" | "all">("attention");
  const [doc, setDoc] = useState<string | null>(null);
  const attention = sim.fields.filter((f) => f.needsAttention && f.decision.status === "pending");
  const unflagged = sim.fields.filter(
    (f) => !f.needsAttention && f.decision.status === "pending",
  ).length;
  const rows = filter === "all" ? sim.fields : sim.fields.filter((f) => f.needsAttention);
  const issues = [
    ...(sim.scenario.failure
      ? [{ tone: "red", text: `Extraction failed: ${sim.scenario.failure}` }]
      : []),
    ...(sim.scenario.duplicate
      ? [
          {
            tone: "violet",
            text: `Likely Duplicate of ${sim.scenario.duplicate.claimId} (${sim.scenario.duplicate.adjuster})`,
          },
        ]
      : []),
    ...sim.warnings.map((w) => ({ tone: "amber", text: w })),
  ];
  return (
    <section className="flex flex-col gap-3 pb-6">
      <div className="flex items-center gap-3">
        {nav}
        <h1
          aria-current={crumb ? "page" : undefined}
          className={crumb ? "text-sm font-medium" : "font-mono text-xl font-semibold"}
        >
          {claimId}
        </h1>
        {badge ?? <LifecycleBadge stage={sim.stage} />}
        <div className="flex-1" />
        <Button
          variant="outline"
          size="sm"
          onClick={() => setDoc(doc === null ? "policy_number" : null)}
        >
          <FileText /> {doc === null ? "Show document" : "Hide document"}
        </Button>
        {sim.scenario.failure && (
          <Button variant="outline" size="sm" onClick={sim.upload}>
            Re-upload
          </Button>
        )}
        {trailing}
      </div>
      {issues.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {issues.map((i) => (
            <span
              key={i.text}
              className={cn(
                "rounded-full px-3 py-1 text-xs",
                i.tone === "red" && "bg-red-100 text-red-900",
                i.tone === "violet" && "bg-violet-100 text-violet-900",
                i.tone === "amber" && "bg-amber-100 text-amber-900",
              )}
            >
              {i.text}
            </span>
          ))}
          {sim.scenario.duplicate && (
            <label className="flex items-center gap-1 text-xs">
              <input
                type="checkbox"
                checked={sim.dupAck}
                onChange={(e) => sim.setDupAck(e.target.checked)}
              />{" "}
              duplicate seen
            </label>
          )}
        </div>
      )}
      <div className="flex items-center gap-2 text-sm">
        <FilterChip on={filter === "attention"} onClick={() => setFilter("attention")}>
          Needs attention ({sim.fields.filter((f) => f.needsAttention).length})
        </FilterChip>
        <FilterChip on={filter === "all"} onClick={() => setFilter("all")}>
          All ({sim.fields.length})
        </FilterChip>
        <div className="flex-1" />
        {unflagged > 0 && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => sim.acceptWhere((f) => !f.needsAttention)}
          >
            Accept {unflagged} unflagged
          </Button>
        )}
      </div>
      <div
        className={cn(
          "grid gap-4",
          doc === null
            ? "grid-cols-1"
            : compact
              ? "grid-cols-[minmax(0,1fr)_380px]"
              : "grid-cols-[minmax(0,1fr)_480px]",
        )}
      >
        <table className="w-full text-sm">
          <thead className="border-b text-left text-xs text-muted-foreground uppercase">
            <tr>
              <th className="py-2">Field</th>
              <th>On the page</th>
              <th>Conf.</th>
              <th className="w-72">Value</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {rows.map((f) => (
              <Row
                key={f.def.key}
                f={f}
                sim={sim}
                active={doc === f.def.key}
                showSource={() => setDoc(f.def.key)}
              />
            ))}
          </tbody>
        </table>
        {doc !== null && (
          <aside className="sticky top-4 self-start">
            <ProofOfLossPage
              extraction={sim.scenario.extraction}
              highlight={doc}
              onPick={setDoc}
              unreadable={sim.scenario.failure !== null}
            />
          </aside>
        )}
      </div>
      {sim.stage === "reviewed" && reviewedFooter !== undefined ? (
        reviewedFooter
      ) : (
        <div
          className={cn(
            "flex items-center justify-end gap-3 border-t pt-3",
            stickyFooter &&
              "sticky bottom-0 z-30 -mx-4 rounded-t-xl bg-white/95 px-4 pb-3 shadow-[0_-4px_12px_rgba(0,0,0,0.06)] backdrop-blur",
          )}
        >
          <span className="text-sm">
            {sim.reviewed}/{sim.fields.length} reviewed · {attention.length} flagged left
          </span>
          {sim.submitErrors.length > 0 && (
            <span className="text-xs text-red-700">{sim.submitErrors.join(" ")}</span>
          )}
          {sim.stage === "reviewed" ? (
            <span className="rounded-md bg-emerald-100 px-3 py-2 text-sm text-emerald-900">
              ✓ Review submitted
            </span>
          ) : (
            <Button onClick={sim.submit}>Submit review</Button>
          )}
        </div>
      )}
    </section>
  );
}

function FilterChip({
  on,
  onClick,
  children,
}: {
  on: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "rounded-full border px-3 py-1",
        on ? "border-neutral-900 bg-neutral-900 text-white" : "bg-white",
      )}
    >
      {children}
    </button>
  );
}

function Row({
  f,
  sim,
  active,
  showSource,
}: {
  f: FieldState;
  sim: Sim;
  active: boolean;
  showSource: () => void;
}) {
  return (
    <tr
      className={cn(
        active && "bg-amber-50",
        f.decision.status !== "pending" && "text-muted-foreground",
      )}
    >
      <td className="py-1.5 pr-2">
        <button
          type="button"
          className="text-left font-medium hover:underline"
          onClick={showSource}
        >
          {f.def.label}
          {f.def.required && <span className="text-red-600">*</span>}
        </button>
      </td>
      <td className="max-w-48 truncate pr-2 font-mono text-xs" title={f.extraction?.raw}>
        {f.extraction?.raw ?? <span className="italic">not found</span>}
        {f.mismatch && <div className="font-sans text-violet-800">form: {f.formValue}</div>}
      </td>
      <td className="pr-2">
        <ConfidencePill confidence={f.extraction?.confidence ?? null} low={f.lowConfidence} />
      </td>
      <td className="pr-2">
        <ValueEditor
          def={f.def}
          value={f.decision.value}
          onChange={(v) => sim.decide(f.def.key, { status: "corrected", value: v })}
        />
      </td>
      <td>
        {f.decision.status === "pending" ? (
          <Button
            size="xs"
            variant="outline"
            onClick={() => sim.decide(f.def.key, { status: "accepted", value: f.decision.value })}
          >
            Accept
          </Button>
        ) : (
          <span
            className={cn(
              "text-xs",
              f.decision.status === "corrected" ? "text-sky-700" : "text-emerald-700",
            )}
          >
            {f.decision.status === "corrected"
              ? `corrected → ${display(f.def, f.decision.value)}`
              : "✓ accepted"}
          </span>
        )}
      </td>
    </tr>
  );
}
