// PROTOTYPE (throwaway): the Claim Lifecycle as the page's navigation. A mark says how far
// the Claim has come, the bar below says which step is on the screen.
import { cn } from "cn";
import { Check } from "lucide-react";
import { Tabs as TabsPrimitive } from "radix-ui";

import type { ClaimDetail } from "../../hooks/use-claim";
import { STATE_NAMES } from "../state-names";
import type { Sim } from "./use-settlement-sim";

export type Step = {
  key: string;
  name: string;
  progress: "done" | "current" | "upcoming";
  // What came of it, or what it takes now.
  note: string;
  canOpen: boolean;
};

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

function intakeSteps(claim: ClaimDetail): Step[] {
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
    },
    {
      key: "fields",
      name: "Review",
      progress: isReviewed ? "done" : isRead ? "current" : "upcoming",
      note: isRead ? STATE_NAMES[claim.state] : "",
      canOpen: isReviewed,
    },
  ];
}

export function stepsBeforeReviewed(claim: ClaimDetail, variant: string): Step[] {
  return [...intakeSteps(claim), ...settlementSteps(variant), upcoming("approval", "Approval")];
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
  return sim.blockers[0] ?? "Ready to accept";
}

export function stepsOfReviewed(claim: ClaimDetail, variant: string, sim: Sim): Step[] {
  const note = settlementNote(sim);
  const isAsked = sim.settlement !== null || sim.run !== null || sim.failure !== null;
  const progress = sim.isLocked ? "done" : "current";
  // Changed items take the Claim back to the items.
  const isOnItems = !isAsked || (sim.isOutdated && sim.run === null);
  const count = `${sim.items.length} listed`;
  const settlement: Step[] =
    variant === "B"
      ? [
          {
            key: "items",
            name: "Damaged Items",
            progress: isOnItems ? "current" : "done",
            note: isOnItems ? note : count,
            canOpen: true,
          },
          {
            key: "report",
            name: "Recommendation",
            progress: isOnItems ? "upcoming" : progress,
            note: isOnItems ? (isAsked ? "Outdated" : "") : note,
            canOpen: isAsked,
          },
        ]
      : [{ key: "settlement", name: "Settlement", progress, note, canOpen: true }];
  return [
    ...intakeSteps(claim),
    ...settlement,
    { ...upcoming("approval", "Approval"), note: sim.isLocked ? "Next" : "" },
  ];
}

const SAID = { done: "done", current: "current step", upcoming: "not yet" } as const;

function StepFace({ step, number, isLast }: { step: Step; number: number; isLast: boolean }) {
  const { progress } = step;
  return (
    <>
      <span className="flex items-center gap-2" aria-hidden>
        <span
          className={cn(
            "grid size-6 shrink-0 place-items-center rounded-full border text-xs font-semibold tabular-nums",
            progress === "done" && "border-emerald-700 bg-emerald-700 text-white",
            progress === "current" && "border-2 border-foreground text-foreground",
            progress === "upcoming" && "text-muted-foreground",
          )}
        >
          {progress === "done" ? <Check className="size-3.5" /> : number}
        </span>
        {!isLast && (
          <span
            className={cn("h-0.5 flex-1", progress === "done" ? "bg-emerald-700" : "bg-border")}
          />
        )}
      </span>
      <span
        className={cn(
          "mt-1.5 block pr-1 text-[0.6875rem] leading-tight wrap-anywhere hyphens-auto sm:pr-3 sm:text-sm",
          progress === "current" && "font-semibold",
          progress === "upcoming" && "text-muted-foreground",
        )}
      >
        {step.name}
        <span className="sr-only"> ({SAID[progress]})</span>
      </span>
      <span
        className={cn(
          "block min-h-4 pr-3 text-xs text-muted-foreground max-sm:hidden",
          progress === "current" && "text-amber-700 dark:text-amber-400",
        )}
      >
        {step.note}
      </span>
    </>
  );
}

// The narrow page has room for one note: the one that asks for something.
function CurrentNote({ steps }: { steps: readonly Step[] }) {
  const current = steps.find(({ progress }) => progress === "current");
  return current === undefined ? null : (
    <p aria-hidden className="text-xs text-amber-700 sm:hidden dark:text-amber-400">
      {current.name}: {current.note}
    </p>
  );
}

const ROW = "flex w-full border-b";
const STEP =
  "flex min-w-0 flex-1 flex-col justify-start pb-2 text-left sm:last:w-28 sm:last:flex-none";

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
            className={cn(
              STEP,
              "-mb-px border-b-2 border-transparent outline-none focus-visible:bg-muted enabled:cursor-pointer enabled:hover:border-border data-[state=active]:border-foreground",
            )}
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
