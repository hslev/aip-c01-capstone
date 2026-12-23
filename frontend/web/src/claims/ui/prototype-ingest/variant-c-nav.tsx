// PROTOTYPE (throwaway) · Variant C, round 2: three ways to move between the
// worklist and a review, replacing round 1's "← My Claims" link.
//   C1 "Breadcrumb + pager": a page per Claim; breadcrumb back, pager through
//      the Awaiting Review queue.
//   C2 "Split view": the worklist stays as a left rail; no "back" at all.
//   C3 "Sheet over list": the review slides over the list; close returns.
// Shared by all three: the URL carries ?open=<claim> (pushed, so browser Back
// works); an unsubmitted review is kept in memory and shown "in progress" in
// the list (no server drafts, so only closing the tab loses it, which warns);
// after submit, "Next" goes to the next Claim awaiting review. Keys: Esc back,
// j / k next / previous Claim.
import { useNavigate, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import {
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  ChevronRight as Sep,
  Plus,
  X,
} from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";

import { CLAIM_ID } from "./fixtures";
import { type Sim, type Stage, useIngestSim } from "./use-ingest-sim";
import { NewClaimDialog, ReviewTable } from "./variant-c-table";
import { LifecycleBadge } from "./widgets";

// Round 3: C1 won; C1a–C1c try where the Awaiting Review → Reviewed change shows.
export type Shell = "C1" | "C1a" | "C1b" | "C1c" | "C2" | "C3";
type Confirm = "banner" | "header" | "footer" | "toast";
const CONFIRM: Record<Shell, Confirm> = {
  C1: "banner",
  C1a: "header",
  C1b: "footer",
  C1c: "toast",
  C2: "banner",
  C3: "banner",
};
export const SHELL_NAMES: Record<Shell, string> = {
  C1: "Breadcrumb + pager · banner on top (round 2)",
  C1a: "Status in the header",
  C1b: "Status at the submit bar",
  C1c: "Toast + auto-advance",
  C2: "Split view",
  C3: "Sheet over list",
};

type ClaimRow = {
  readonly id: string;
  readonly holder: string;
  readonly region: string;
  readonly loss: string;
  readonly stage: Stage;
  readonly age: string;
  readonly sim: Sim | null;
};

export function VariantCNav({
  sim,
  shell,
  threshold,
}: {
  sim: Sim;
  shell: Shell;
  threshold: number;
}) {
  // A second Claim awaiting review, so the queue has somewhere to go (reuses the clean fixture).
  const sim2 = useIngestSim("clean", "review", threshold);
  const search: { open?: string } = useSearch({ strict: false });
  const navigate = useNavigate();
  const [dialog, setDialog] = useState(false);
  const [toast, setToast] = useState<{ id: string; next: string | undefined } | null>(null);
  const prevStages = useRef<Record<string, Stage>>({});
  const confirm = CONFIRM[shell];
  const isC1 = shell.startsWith("C1");

  const rows: ClaimRow[] = [
    ...(sim.stage === "start"
      ? []
      : [
          {
            id: CLAIM_ID,
            holder: sim.stage === "review" || sim.stage === "reviewed" ? "Maria T. Alvarez" : "—",
            region: "LA",
            loss: "2026-08-29",
            stage: sim.stage,
            age: "just now",
            sim,
          },
        ]),
    {
      id: "CLM-2026-00498",
      holder: "D. Nguyen",
      region: "TX",
      loss: "2026-09-11",
      stage: sim2.stage,
      age: "2 days",
      sim: sim2,
    },
    {
      id: "CLM-2026-00417",
      holder: "M. Alvarez",
      region: "LA",
      loss: "2026-08-29",
      stage: "reviewed",
      age: "3 weeks",
      sim: null,
    },
    {
      id: "CLM-2026-00511",
      holder: "R. Baptiste",
      region: "PR",
      loss: "2026-10-03",
      stage: "reviewed",
      age: "6 days",
      sim: null,
    },
  ];
  const queue = rows.filter((r) => r.stage === "review");
  const open = rows.find((r) => r.id === search.open) ?? null;
  const go = (id: string | undefined) =>
    void navigate({
      to: "/",
      search: (prev: Record<string, unknown>) => ({ ...prev, open: id }) as never,
    });

  // Next / previous among Claims awaiting review, relative to the open one.
  const step = (d: 1 | -1) => {
    if (queue.length === 0) return;
    const i = open ? queue.findIndex((q) => q.id === open.id) : -1;
    const next = queue[(i + d + queue.length) % queue.length];
    if (next) go(next.id);
  };
  const nextAfterSubmit = open ? queue.find((q) => q.id !== open.id) : undefined;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target;
      if (
        t instanceof HTMLElement &&
        t.closest("input, textarea, select, [contenteditable]") !== null
      )
        return;
      if (e.key === "Escape" && open) go(undefined);
      if (e.key === "j") step(1);
      if (e.key === "k") step(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // C1c: on submit, move straight on (next Claim, or the list) and confirm with a toast.
  useEffect(() => {
    for (const r of rows) {
      const prev = prevStages.current[r.id];
      if (confirm === "toast" && prev === "review" && r.stage === "reviewed" && open?.id === r.id) {
        const next = queue.find((q) => q.id !== r.id)?.id;
        setToast({ id: r.id, next });
        go(next);
      }
      prevStages.current[r.id] = r.stage;
    }
  });
  useEffect(() => {
    if (toast === null) return undefined;
    const t = setTimeout(() => setToast(null), 8000);
    return () => clearTimeout(t);
  }, [toast]);

  // Unsubmitted decisions live only in this tab: warn before it closes.
  const dirty = rows.some((r) => r.sim && r.stage === "review" && r.sim.reviewed > 0);
  useEffect(() => {
    if (!dirty) return undefined;
    const onUnload = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", onUnload);
    return () => window.removeEventListener("beforeunload", onUnload);
  }, [dirty]);

  const pager = open && open.stage === "review" && (
    <Pager index={queue.findIndex((q) => q.id === open.id)} total={queue.length} step={step} />
  );
  const detail = open && (
    <Detail
      row={open}
      compact={shell === "C2"}
      nextAfterSubmit={nextAfterSubmit?.id}
      go={go}
      confirm={confirm}
      crumb={isC1}
      nav={
        isC1 ? (
          <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-sm">
            <button
              type="button"
              className="text-muted-foreground hover:text-foreground hover:underline"
              onClick={() => go(undefined)}
            >
              My Claims
            </button>
            <Sep className="size-4 text-muted-foreground" />
          </nav>
        ) : shell === "C3" ? (
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label="Close review (Esc)"
            onClick={() => go(undefined)}
          >
            <X />
          </Button>
        ) : null
      }
      trailing={shell === "C2" ? null : pager}
    />
  );
  const newClaim = dialog && (
    <NewClaimDialog
      sim={sim}
      close={() => {
        setDialog(false);
      }}
    />
  );

  const toastEl = toast && (
    <div
      role="status"
      className="fixed bottom-20 left-6 z-50 flex animate-in items-center gap-3 rounded-xl bg-neutral-900 px-4 py-3 text-sm text-white shadow-2xl slide-in-from-bottom-4"
    >
      <Check className="size-4 text-emerald-400" />
      <span>
        <span className="font-mono">{toast.id}</span> is now <b>Reviewed</b>
        {toast.next ? (
          <span className="text-neutral-400"> · moved on to the next Claim</span>
        ) : (
          <span className="text-neutral-400"> · queue empty</span>
        )}
      </span>
      <button type="button" className="underline" onClick={() => go(toast.id)}>
        View
      </button>
      <button type="button" aria-label="Dismiss" onClick={() => setToast(null)}>
        <X className="size-4" />
      </button>
    </div>
  );

  switch (shell) {
    case "C1":
    case "C1a":
    case "C1b":
    case "C1c":
      return (
        <>
          {open ? (
            detail
          ) : (
            <Worklist
              rows={rows}
              go={go}
              newClaim={() => setDialog(true)}
              queue={queue.length}
              activeId={confirm === "toast" ? toast?.id : undefined}
              flash={confirm === "toast" ? toast?.id : undefined}
            />
          )}
          {newClaim}
          {toastEl}
        </>
      );
    case "C2":
      return (
        <>
          <div className="grid grid-cols-[17rem_minmax(0,1fr)] gap-5">
            <Rail rows={rows} open={open?.id} go={go} newClaim={() => setDialog(true)} />
            <div className="min-w-0">
              {detail ?? (
                <div className="flex h-80 flex-col items-center justify-center gap-2 rounded-xl border border-dashed text-sm text-muted-foreground">
                  <p>Select a Claim on the left.</p>
                  {queue[0] && (
                    <Button size="sm" variant="outline" onClick={() => go(queue[0]?.id)}>
                      Start with the oldest awaiting review <kbd className="ml-1 text-xs">j</kbd>
                    </Button>
                  )}
                </div>
              )}
            </div>
          </div>
          {newClaim}
        </>
      );
    case "C3":
      return (
        <>
          <Worklist
            rows={rows}
            go={go}
            newClaim={() => setDialog(true)}
            queue={queue.length}
            activeId={open?.id}
          />
          {open && (
            <div className="fixed inset-0 z-50">
              <button
                type="button"
                aria-label="Close review"
                className="absolute inset-0 h-full w-full cursor-default bg-black/30"
                onClick={() => go(undefined)}
              />
              <div
                role="dialog"
                aria-label={`Review ${open.id}`}
                className="absolute inset-y-0 right-0 flex w-[min(78rem,92vw)] flex-col overflow-y-auto border-l bg-white p-6 shadow-2xl"
              >
                {detail}
              </div>
            </div>
          )}
          {newClaim}
        </>
      );
    default:
      return shell satisfies never;
  }
}

function Pager({
  index,
  total,
  step,
}: {
  index: number;
  total: number;
  step: (d: 1 | -1) => void;
}) {
  return (
    <div className="flex items-center gap-1 rounded-lg border px-1 text-sm">
      <Button
        size="icon-sm"
        variant="ghost"
        aria-label="Previous Claim (k)"
        onClick={() => step(-1)}
      >
        <ChevronLeft />
      </Button>
      <span className="px-1 text-muted-foreground tabular-nums">
        {index + 1} of {total} awaiting review
      </span>
      <Button size="icon-sm" variant="ghost" aria-label="Next Claim (j)" onClick={() => step(1)}>
        <ChevronRight />
      </Button>
    </div>
  );
}

function Progress({ row }: { row: ClaimRow }) {
  const done = row.sim?.reviewed ?? 0;
  const total = row.sim?.fields.length ?? 21;
  if (row.stage !== "review" || done === 0) return null;
  return (
    <span className="ml-2 text-xs text-sky-800" title="Kept in this browser until you submit">
      in progress {done}/{total}
    </span>
  );
}

function Worklist({
  rows,
  go,
  newClaim,
  queue,
  activeId,
  flash,
}: {
  rows: readonly ClaimRow[];
  go: (id: string) => void;
  newClaim: () => void;
  queue: number;
  activeId?: string | undefined;
  flash?: string | undefined;
}) {
  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-semibold">My Claims</h1>
        <span className="text-sm text-muted-foreground">{queue} awaiting review</span>
        <div className="flex-1" />
        <Button onClick={newClaim}>
          <Plus /> New Claim
        </Button>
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
          {rows.map((r) => (
            <tr
              key={r.id}
              onClick={() => go(r.id)}
              className={cn(
                "group cursor-pointer hover:bg-neutral-50",
                activeId === r.id && "bg-sky-50",
                flash === r.id && "bg-emerald-50 transition-colors duration-1000",
              )}
            >
              <td className="py-2.5 font-mono">{r.id}</td>
              <td>{r.holder}</td>
              <td>{r.region}</td>
              <td>{r.loss}</td>
              <td>
                <LifecycleBadge stage={r.stage} />
                <Progress row={r} />
                {flash === r.id && (
                  <span className="ml-2 text-xs text-emerald-700">just now, by you</span>
                )}
                {r.stage === "uploading" && (
                  <span className="ml-2 text-xs">{r.sim?.uploadPct}% uploaded</span>
                )}
              </td>
              <td>{r.age}</td>
              <td className="text-right text-muted-foreground">
                <ChevronRight className="inline size-4 opacity-0 group-hover:opacity-100" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-xs text-muted-foreground">
        Click a row to open it · <kbd>j</kbd> opens the oldest awaiting review
      </p>
    </section>
  );
}

function Rail({
  rows,
  open,
  go,
  newClaim,
}: {
  rows: readonly ClaimRow[];
  open: string | undefined;
  go: (id: string) => void;
  newClaim: () => void;
}) {
  return (
    <aside className="sticky top-4 flex flex-col gap-2 self-start">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold">My Claims</h1>
        <Button size="sm" onClick={newClaim}>
          <Plus /> New
        </Button>
      </div>
      <ul className="flex flex-col gap-1">
        {rows.map((r) => (
          <li key={r.id}>
            <button
              type="button"
              onClick={() => go(r.id)}
              aria-current={open === r.id ? "page" : undefined}
              className={cn(
                "flex w-full flex-col gap-1 rounded-lg border px-3 py-2 text-left text-sm hover:bg-neutral-50",
                open === r.id && "border-sky-500 bg-sky-50 ring-1 ring-sky-500",
              )}
            >
              <span className="flex items-center justify-between">
                <span className="font-mono text-xs">{r.id}</span>
                <LifecycleBadge stage={r.stage} />
              </span>
              <span className="text-xs text-muted-foreground">
                {r.holder} · {r.region} · {r.loss}
              </span>
              {r.sim && r.stage === "review" && r.sim.reviewed > 0 && (
                <span className="h-1 overflow-hidden rounded bg-neutral-200">
                  <span
                    className="block h-full bg-sky-600"
                    style={{ width: `${(r.sim.reviewed / r.sim.fields.length) * 100}%` }}
                  />
                </span>
              )}
            </button>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">
        <kbd>j</kbd> / <kbd>k</kbd> next / previous awaiting review
      </p>
    </aside>
  );
}

function Detail({
  row,
  nav,
  trailing,
  compact,
  nextAfterSubmit,
  go,
  confirm,
  crumb,
}: {
  row: ClaimRow;
  nav: ReactNode;
  trailing: ReactNode;
  compact: boolean;
  nextAfterSubmit: string | undefined;
  go: (id: string | undefined) => void;
  confirm: Confirm;
  crumb: boolean;
}) {
  const sim = row.sim;
  const header = (
    <div className="flex items-center gap-3">
      {nav}
      <h1
        aria-current={crumb ? "page" : undefined}
        className={crumb ? "text-sm font-medium" : "font-mono text-xl font-semibold"}
      >
        {row.id}
      </h1>
      <LifecycleBadge stage={row.stage} />
    </div>
  );
  if (sim === null)
    return (
      <section className="flex flex-col gap-4">
        {header}
        <p className="text-sm text-muted-foreground">
          Reviewed {row.age} ago. (The read-only view isn't part of this prototype.)
        </p>
      </section>
    );
  if (row.stage === "review" || row.stage === "reviewed")
    return (
      <div className="flex flex-col gap-3">
        {row.stage === "reviewed" && confirm === "banner" && (
          <div className="flex items-center gap-3 rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-950">
            <span className="flex-1">
              <b>Review submitted.</b> Originals are kept beside your corrections.
            </span>
            {nextAfterSubmit && (
              <Button size="sm" onClick={() => go(nextAfterSubmit)}>
                Next: {nextAfterSubmit} <kbd className="ml-1 text-xs opacity-70">j</kbd>
              </Button>
            )}
            <Button size="sm" variant="outline" onClick={() => go(undefined)}>
              Back to My Claims <kbd className="ml-1 text-xs opacity-70">Esc</kbd>
            </Button>
          </div>
        )}
        <ReviewTable
          sim={sim}
          claimId={row.id}
          nav={nav}
          crumb={crumb}
          compact={compact}
          stickyFooter={confirm === "footer"}
          trailing={
            confirm === "header" && row.stage === "reviewed" ? (
              <NextActions next={nextAfterSubmit} go={go} />
            ) : (
              trailing
            )
          }
          {...(confirm === "header" && row.stage === "reviewed"
            ? {
                badge: <StatusChange />,
                reviewedFooter: (
                  <p className="border-t pt-3 text-right text-xs text-muted-foreground">
                    Reviewed just now by you · originals kept beside your corrections
                  </p>
                ),
              }
            : {})}
          {...(confirm === "footer"
            ? {
                reviewedFooter: (
                  <div className="sticky bottom-0 z-30 -mx-4 flex animate-in items-center gap-3 rounded-t-xl border-t-4 border-emerald-500 bg-emerald-50 px-4 py-3 text-sm text-emerald-950 shadow-[0_-4px_12px_rgba(0,0,0,0.06)] fade-in">
                    <Check className="size-5 text-emerald-600" />
                    <span className="flex-1">
                      <b>Reviewed.</b>{" "}
                      {sim.fields.filter((f) => f.decision.status === "corrected").length}{" "}
                      corrected, {sim.fields.filter((f) => f.decision.status === "accepted").length}{" "}
                      accepted · originals kept beside your corrections.
                    </span>
                    <NextActions next={nextAfterSubmit} go={go} />
                  </div>
                ),
              }
            : {})}
        />
      </div>
    );
  return (
    <section className="flex flex-col gap-4">
      {header}
      <div className="flex flex-col gap-2 rounded-xl border p-5 text-sm">
        {row.stage === "opened" ? (
          <>
            <p>Opened from the form. Attach its Proof of Loss to start extraction.</p>
            <Button className="self-start" onClick={sim.upload}>
              Attach Proof of Loss
            </Button>
          </>
        ) : (
          <>
            <div className="h-2 w-full overflow-hidden rounded bg-sky-100">
              <div
                className={cn(
                  "h-full bg-sky-500",
                  row.stage === "extracting" && "w-1/3 animate-pulse",
                )}
                style={row.stage === "uploading" ? { width: `${sim.uploadPct}%` } : undefined}
              />
            </div>
            <p className="text-muted-foreground">
              {row.stage === "uploading"
                ? `Uploading… ${sim.uploadPct}%`
                : "Extracting. This page switches to the review when it's ready."}
            </p>
          </>
        )}
      </div>
    </section>
  );
}

// C1a: the badge itself shows the transition, where the Claim's state always lives.
function StatusChange() {
  return (
    <span className="flex animate-in items-center gap-1.5 text-xs zoom-in-95 fade-in">
      <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-neutral-500 line-through">
        Awaiting Review
      </span>
      <ArrowRight className="size-3 text-muted-foreground" />
      <span className="flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 font-medium text-emerald-800 ring-2 ring-emerald-300">
        <Check className="size-3" /> Reviewed
      </span>
    </span>
  );
}

function NextActions({
  next,
  go,
}: {
  next: string | undefined;
  go: (id: string | undefined) => void;
}) {
  return (
    <div className="flex items-center gap-2">
      {next ? (
        <Button size="sm" onClick={() => go(next)}>
          Next: {next} <kbd className="ml-1 text-xs opacity-70">j</kbd>
        </Button>
      ) : (
        <span className="text-xs text-muted-foreground">Nothing else awaiting review</span>
      )}
      <Button size="sm" variant="outline" onClick={() => go(undefined)}>
        My Claims <kbd className="ml-1 text-xs opacity-70">Esc</kbd>
      </Button>
    </div>
  );
}
