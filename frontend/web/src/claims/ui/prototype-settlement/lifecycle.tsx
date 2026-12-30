// PROTOTYPE (throwaway): the Claim Lifecycle as the page's navigation. One line carries the
// progress: how far it is filled says how much is done, its colour says how it goes. The
// step on the screen has a tinted label, so that no second line competes with the first.
import { cn } from "cn";
import { Check } from "lucide-react";
import { Tabs as TabsPrimitive } from "radix-ui";

import type { ClaimDetail } from "../../hooks/use-claim";
import { FIELD_NAMES } from "../field-names";
import { STATE_NAMES } from "../state-names";
import type { Sim } from "./use-settlement-sim";

export type Step = {
  key: string;
  name: string;
  progress: "done" | "current" | "upcoming";
  // What came of it, or what it takes now.
  note: string;
  canOpen: boolean;
  // How much of a current step is done, from 0 to 1.
  share?: number;
  tone?: Tone;
};
// The Adjuster's turn, something in the way, or the system at work.
type Tone = "active" | "attention" | "working";

const upcoming = (key: string, name: string): Step => ({
  key,
  name,
  progress: "upcoming",
  note: "",
  canOpen: false,
});

// B gives the items and the recommendation a step each; A and C have them on one page.
function settlementSteps(variant: string): Step[] {
  return variant === "B"
    ? [upcoming("items", "Damaged Items"), upcoming("report", "Recommendation")]
    : [upcoming("settlement", "Settlement")];
}

const FIELD_COUNT = Object.keys(FIELD_NAMES).length;

function intakeSteps(claim: ClaimDetail, decidedCount: number): Step[] {
  const isRead = claim.state === "awaiting_review" || claim.state === "reviewed";
  const isReviewed = claim.state === "reviewed";
  return [
    {
      key: "document",
      name: "Proof of Loss",
      progress: isRead ? "done" : "current",
      note: isRead
        ? claim.extractionFailure === null
          ? "Extracted"
          : "Not readable"
        : STATE_NAMES[claim.state],
      canOpen: isReviewed && claim.hasDocument,
      share: claim.state === "extracting" ? 0.6 : 0.15,
      tone: claim.state === "extracting" ? "working" : "active",
    },
    {
      key: "fields",
      name: "Review",
      progress: isReviewed ? "done" : isRead ? "current" : "upcoming",
      note:
        claim.state === "awaiting_review" && decidedCount > 0
          ? `${decidedCount} of ${FIELD_COUNT} fields`
          : isRead
            ? STATE_NAMES[claim.state]
            : "",
      canOpen: isReviewed,
      share: decidedCount / FIELD_COUNT,
    },
  ];
}

export function stepsBeforeReviewed(
  claim: ClaimDetail,
  variant: string,
  decidedCount: number,
): Step[] {
  return [
    ...intakeSteps(claim, decidedCount),
    ...settlementSteps(variant),
    upcoming("approval", "Approval"),
  ];
}

// What the settlement waits for. It shows from the other steps too, so that nobody has to
// go and look whether a run is done.
function settlementNote(sim: Sim): string {
  if (sim.isLocked) return "Settlement Proposed";
  if (sim.run !== null) return "Preparing…";
  if (sim.isOutdated) return "Outdated, ask again";
  if (sim.failure !== null && !sim.isByHand) {
    return sim.failure.kind === "blocked" ? "Reword an item" : "Failed, try again";
  }
  if (sim.items.length === 0) return "List the damaged items";
  if (sim.settlement === null) return "Ask for a recommendation";
  return (
    sim.blockers[0] ?? (sim.editCount > 0 || sim.isByHand ? "Ready to propose" : "Ready to accept")
  );
}

function settlementTone(sim: Sim): Tone {
  if (sim.run !== null) return "working";
  const isStuck = sim.isOutdated || (sim.failure !== null && !sim.isByHand);
  // An open edit is work in progress, not a problem.
  return isStuck || (sim.settlement !== null && sim.blockers.length > (sim.draftCount > 0 ? 1 : 0))
    ? "attention"
    : "active";
}

// How much of the recommendation is there: preparing it is the first half, and each
// decided item adds to the second. Only what can be accepted gets close to the end.
function decidedShare(sim: Sim): number {
  if (sim.run !== null) return 0.5 * Math.min(1, sim.run.seconds / 100);
  if (sim.settlement === null) return 0;
  const { lines, leftOut } = sim.settlement;
  const decided = lines.length === 0 ? 0 : 1 - leftOut.length / lines.length;
  return 0.5 + (sim.canPropose ? 0.4 : 0.3) * decided;
}

export function stepsOfReviewed(claim: ClaimDetail, variant: string, sim: Sim): Step[] {
  const note = settlementNote(sim);
  const isAsked = sim.settlement !== null || sim.run !== null || sim.failure !== null;
  const progress = sim.isLocked ? "done" : "current";
  // Changed items take the Claim back to the items.
  const isOnItems = !isAsked || (sim.isOutdated && sim.run === null);
  const tone = settlementTone(sim);
  const itemsShare = sim.items.length === 0 ? 0 : 0.5;
  const count = `${sim.items.length} listed`;
  const settlement: Step[] =
    variant === "B"
      ? [
          {
            key: "items",
            name: "Damaged Items",
            progress: isOnItems ? "current" : "done",
            note: isOnItems ? note : count,
            share: itemsShare,
            tone,
            canOpen: true,
          },
          {
            key: "report",
            name: "Recommendation",
            progress: isOnItems ? "upcoming" : progress,
            note: isOnItems ? (isAsked ? "Outdated" : "") : note,
            canOpen: isAsked,
            share: decidedShare(sim),
            tone,
          },
        ]
      : [
          {
            key: "settlement",
            name: "Settlement",
            progress,
            note,
            canOpen: true,
            // Listing the items is the first quarter; an Outdated recommendation is back there.
            share: isOnItems ? itemsShare / 2 : 0.25 + 0.75 * decidedShare(sim),
            tone,
          },
        ];
  return [
    ...intakeSteps(claim, 0),
    ...settlement,
    { ...upcoming("approval", "Approval"), note: sim.isLocked ? "Next" : "" },
  ];
}

const SAID = { done: "done", current: "current step", upcoming: "not yet" } as const;

const FILL: Record<Tone, string> = {
  active: "bg-blue-600",
  attention: "bg-amber-600",
  working: "bg-blue-600",
};
const NOTE: Record<Tone, string> = {
  active: "text-blue-700 dark:text-blue-400",
  attention: "text-amber-700 dark:text-amber-400",
  working: "text-blue-700 dark:text-blue-400",
};
const DONE = "bg-emerald-700";

// Its circle, and the stretch of the line that leads to the next step.
function Track({ step, number, isLast }: { step: Step; number: number; isLast: boolean }) {
  const { progress, share = 0, tone = "active" } = step;
  const fill = progress === "done" ? DONE : FILL[tone];
  const filled = progress === "done" ? 1 : progress === "current" ? share : 0;
  return (
    <span className="flex items-center" aria-hidden>
      <span
        className={cn(
          "grid size-7 shrink-0 place-items-center rounded-full text-xs font-semibold tabular-nums",
          progress === "upcoming" ? "bg-muted text-muted-foreground" : cn(fill, "text-white"),
        )}
      >
        {progress === "done" ? (
          <Check className="size-4" />
        ) : progress === "current" && tone === "attention" ? (
          "!"
        ) : (
          number
        )}
      </span>
      {!isLast && (
        <span className="h-1.5 flex-1 bg-muted">
          <span
            data-share={filled.toFixed(2)}
            className={cn(
              "block h-full transition-[width] duration-500 motion-reduce:transition-none",
              fill,
              filled < 1 && "rounded-r-full",
              progress === "current" && tone === "working" && "motion-safe:animate-pulse",
            )}
            style={{ width: `${filled * 100}%` }}
          />
        </span>
      )}
    </span>
  );
}

function StepFace({ step, number, isLast }: { step: Step; number: number; isLast: boolean }) {
  const { progress, tone = "active" } = step;
  return (
    <>
      <Track step={step} number={number} isLast={isLast} />
      <span className="mt-1.5 mr-1 -ml-1 block rounded-md px-1 py-1 group-focus-visible:ring-2 group-focus-visible:ring-ring group-enabled:group-hover:bg-muted/60 group-data-[state=active]:bg-muted sm:mr-3 sm:-ml-2 sm:self-start sm:px-2">
        <span
          className={cn(
            "block text-[0.6875rem] leading-tight wrap-anywhere hyphens-auto sm:text-sm",
            progress === "current" && "font-semibold",
            progress === "upcoming" && "text-muted-foreground",
          )}
        >
          {step.name}
          <span className="sr-only"> ({SAID[progress]})</span>
        </span>
        <span
          className={cn(
            "block text-xs empty:hidden max-sm:hidden",
            progress === "current" ? NOTE[tone] : "text-muted-foreground",
          )}
        >
          {step.note}
        </span>
      </span>
    </>
  );
}

// The narrow page has room for one note: the one that asks for something.
function CurrentNote({ steps }: { steps: readonly Step[] }) {
  const current = steps.find(({ progress }) => progress === "current");
  return current === undefined ? null : (
    <p aria-hidden className={cn("text-xs sm:hidden", NOTE[current.tone ?? "active"])}>
      {current.name}: {current.note}
    </p>
  );
}

const ROW = "flex w-full";
const STEP =
  "group flex min-w-0 flex-1 flex-col justify-start text-left outline-none enabled:cursor-pointer sm:last:w-28 sm:last:flex-none";

// Below a <Tabs>: each step that has something to show opens it.
export function LifecycleTabs({ steps }: { steps: readonly Step[] }) {
  return (
    <div className="flex flex-col gap-2">
      <TabsPrimitive.List aria-label="Claim Lifecycle" className={ROW}>
        {steps.map((step, i) => (
          <TabsPrimitive.Trigger
            key={step.key}
            value={step.key}
            disabled={!step.canOpen}
            className={STEP}
          >
            <StepFace step={step} number={i + 1} isLast={i === steps.length - 1} />
          </TabsPrimitive.Trigger>
        ))}
      </TabsPrimitive.List>
      <CurrentNote steps={steps} />
    </div>
  );
}

// The same path while there is only one thing to do.
export function LifecyclePath({ steps }: { steps: readonly Step[] }) {
  return (
    <div className="flex flex-col gap-2">
      <ol aria-label="Claim Lifecycle" className={ROW}>
        {steps.map((step, i) => (
          <li
            key={step.key}
            aria-current={step.progress === "current" ? "step" : undefined}
            className={STEP}
          >
            <StepFace step={step} number={i + 1} isLast={i === steps.length - 1} />
          </li>
        ))}
      </ol>
      <CurrentNote steps={steps} />
    </div>
  );
}
