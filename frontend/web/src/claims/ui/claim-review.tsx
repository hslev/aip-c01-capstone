import { cn } from "cn";
import { type RefObject, useEffect, useId, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";

import type { ClaimDetail, FieldKey } from "../hooks/use-claim";
import type { ClaimSummary, LikelyDuplicate } from "../hooks/use-claims";
import {
  type ReviewDecisions,
  type ReviewRow,
  reviewRows,
  useReviewDraft,
} from "../hooks/use-review";
import { useSubmitReview } from "../hooks/use-submit-review";
import { DocumentView } from "./document-view";
import { DuplicateHint } from "./duplicate-hint";
import { failureText, WAKING_TEXT } from "./failure-text";
import { EXTRACTION_FAILURE_TEXT, warningText } from "./review-text";
import { ReviewTable } from "./review-table";

type Filter = "attention" | "all";

// Why there is nothing to accept, what is missing, and what doesn't fit together.
function Hints({
  claim: { extractionFailure, hasRedactionFailed, warnings },
}: {
  claim: ClaimDetail;
}) {
  return (
    <>
      {extractionFailure !== null && (
        <p className="rounded-md border border-destructive p-3 text-sm">
          <strong>No fields could be read.</strong> {EXTRACTION_FAILURE_TEXT[extractionFailure]}{" "}
          Replace the document, or fill in what you know and submit the Review.
        </p>
      )}
      {hasRedactionFailed && (
        <p className="rounded-md border p-3 text-sm">
          <strong>There is no redacted copy of this document.</strong> Its personal details couldn't
          be masked. The fields below aren't affected, and you can submit the Review.
        </p>
      )}
      {warnings.length > 0 && (
        <ul aria-label="Check these" className="flex flex-col gap-1 rounded-md border p-3 text-sm">
          {warnings.map((warning) => (
            <li key={`${warning.check} ${warning.fields.join(" ")}`}>{warningText(warning)}</li>
          ))}
        </ul>
      )}
    </>
  );
}

function FilterButton({
  isOn,
  onClick,
  children,
}: {
  isOn: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <Button size="sm" variant={isOn ? "default" : "outline"} aria-pressed={isOn} onClick={onClick}>
      {children}
    </Button>
  );
}

function Filters({
  rows,
  filter,
  onFilter,
}: {
  rows: readonly ReviewRow[];
  filter: Filter;
  onFilter: (filter: Filter) => void;
}) {
  const flaggedCount = rows.filter(({ reasons }) => reasons.length > 0).length;
  return (
    <>
      <FilterButton
        isOn={filter === "attention"}
        onClick={() => {
          onFilter("attention");
        }}
      >
        {`Needs attention (${flaggedCount})`}
      </FilterButton>
      <FilterButton
        isOn={filter === "all"}
        onClick={() => {
          onFilter("all");
        }}
      >
        {`All (${rows.length})`}
      </FilterButton>
    </>
  );
}

// One click for everything that needs no look. Gone when there is nothing left to accept.
function AcceptUnflagged({
  rows,
  decisions,
  isLocked,
  onAccept,
}: {
  rows: readonly ReviewRow[];
  decisions: ReviewDecisions;
  isLocked: boolean;
  onAccept: (fields: readonly FieldKey[]) => void;
}) {
  const unflagged = rows
    .filter(({ field, reasons }) => reasons.length === 0 && decisions[field] === undefined)
    .map(({ field }) => field);
  return (
    unflagged.length > 0 && (
      <Button
        size="sm"
        variant="outline"
        className="ml-auto"
        disabled={isLocked}
        onClick={(event) => {
          // This button is about to go, so the focus moves to the one beside it.
          event.currentTarget.parentElement?.querySelector("button")?.focus();
          onAccept(unflagged);
        }}
      >
        Accept {unflagged.length} unflagged
      </Button>
    )
  );
}

function progressText(rows: readonly ReviewRow[], decisions: ReviewDecisions): string {
  const open = rows.filter(({ field }) => decisions[field] === undefined);
  const flagged = open.filter(({ reasons }) => reasons.length > 0).length;
  const progress = `${rows.length - open.length} of ${rows.length} reviewed`;
  return flagged === 0 ? progress : `${progress} · ${flagged} flagged left`;
}

type Submission = ReturnType<typeof useSubmitReview>;

// Nothing is merged or blocked: the Adjuster only has to say that they looked.
function DuplicateCheck({
  duplicate,
  isAcknowledged,
  isLocked,
  onAcknowledge,
}: {
  duplicate: LikelyDuplicate;
  isAcknowledged: boolean;
  isLocked: boolean;
  onAcknowledge: (isAcknowledged: boolean) => void;
}) {
  const textId = useId();
  return (
    <div className="mr-auto flex flex-col gap-1">
      <DuplicateHint id={textId} duplicate={duplicate} />
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          aria-describedby={textId}
          checked={isAcknowledged}
          disabled={isLocked}
          onChange={(event) => {
            onAcknowledge(event.currentTarget.checked);
          }}
        />
        I have checked that this Claim isn't a duplicate
      </label>
    </div>
  );
}

// Stays in view, however long the table is.
function SubmitBar({
  duplicate,
  draft: { isDuplicateAcknowledged, acknowledgeDuplicate },
  progress,
  submission: { failure, isSubmitting, isWaiting },
  refusalCount,
  onSubmit,
}: {
  duplicate: LikelyDuplicate | null;
  draft: ReturnType<typeof useReviewDraft>;
  progress: string;
  submission: Submission;
  refusalCount: number;
  onSubmit: () => void;
}) {
  return (
    <div className="sticky bottom-0 flex flex-wrap items-center justify-end gap-4 border-t bg-background py-3 text-sm">
      {duplicate !== null && (
        <DuplicateCheck
          duplicate={duplicate}
          isAcknowledged={isDuplicateAcknowledged}
          isLocked={isSubmitting}
          onAcknowledge={acknowledgeDuplicate}
        />
      )}
      {failure !== null && (
        <p role="alert" className="text-destructive">
          {failure.kind === "Conflict"
            ? "This Claim isn't awaiting a Review any more. Reload the page to see it as it is."
            : failureText(failure)}
        </p>
      )}
      {refusalCount > 0 && (
        <p role="alert" className="text-destructive">
          {refusalCount === 1 ? "1 field needs" : `${refusalCount} fields need`} another look.
        </p>
      )}
      {/* Always there, so a screen reader announces each change of its text. */}
      <output>{isWaiting ? WAKING_TEXT : progress}</output>
      <Button
        disabled={isSubmitting || (duplicate !== null && !isDuplicateAcknowledged)}
        onClick={onSubmit}
      >
        Submit review
      </Button>
    </div>
  );
}

// Puts the cursor where the first change is needed, once per refusal.
function useFocusOnRefusal(refusedAt: number) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (refusedAt > 0) {
      ref.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
    }
  }, [refusedAt]);
  return ref;
}

// The document may have come to lie on the row it was asked from, or the bar at the bottom
// may lie there.
function useShownRowInView(ref: RefObject<HTMLElement | null>, shownField: FieldKey | null) {
  useEffect(() => {
    if (shownField !== null) {
      ref.current
        ?.querySelector('tr:has([aria-pressed="true"])')
        ?.scrollIntoView({ block: "nearest" });
    }
  }, [ref, shownField]);
}

// Side by side, table and document take what the page leaves free on the right.
const SIDE_BY_SIDE =
  "xl:mr-[max(-9rem,calc((72rem-100vw)/2))] xl:grid xl:grid-cols-[minmax(0,1fr)_24rem]";

// What scrolls into view keeps clear of the bar at the bottom, and of the document at the
// top where it isn't beside the table.
const CLEAR_OF_BAR = "[&_:is(tr,button,input,select)]:scroll-mb-48";
const CLEAR_OF_DOCUMENT = "max-xl:[&_:is(tr,button,input,select)]:scroll-mt-[45svh]";

// The table, and beside it the place in the document that somebody asked for.
function FieldsAndDocument({
  claim,
  rows,
  draft,
  submission,
}: {
  claim: ClaimDetail;
  rows: readonly ReviewRow[];
  draft: ReturnType<typeof useReviewDraft>;
  submission: Submission;
}) {
  const [shownField, setShownField] = useState<FieldKey | null>(null);
  const tableRef = useFocusOnRefusal(submission.refusedAt);
  useShownRowInView(tableRef, shownField);
  const shownRow = claim.hasDocument ? rows.find(({ field }) => field === shownField) : undefined;
  return (
    <div className={cn("flex flex-col gap-6", shownRow !== undefined && SIDE_BY_SIDE)}>
      <div
        ref={tableRef}
        className={cn("@container", CLEAR_OF_BAR, shownRow !== undefined && CLEAR_OF_DOCUMENT)}
      >
        <ReviewTable
          rows={rows}
          decisions={draft.decisions}
          refusals={submission.refusalsFor(draft.decisions)}
          wasRead={claim.extractionFailure === null}
          shownField={shownField}
          isLocked={submission.isSubmitting}
          onDecide={draft.decide}
          onShow={setShownField}
        />
      </div>
      {shownRow !== undefined && (
        <DocumentView
          claim={claim}
          row={shownRow}
          onClose={() => {
            // The button that had the focus is about to go: back to the field's own.
            tableRef.current?.querySelector<HTMLElement>('[aria-pressed="true"]')?.focus();
            setShownField(null);
          }}
        />
      )}
    </div>
  );
}

// A Claim that awaits its Review: decide every field, then submit them all at once.
export function ClaimReview({
  claim,
  onReviewed,
}: {
  claim: ClaimDetail;
  onReviewed: (claim: ClaimSummary) => void;
}) {
  const rows = reviewRows(claim);
  const draft = useReviewDraft(claim);
  const [filter, setFilter] = useState<Filter>("attention");
  const submission = useSubmitReview(claim, {
    onReviewed,
  });
  // A refused field is in view, whatever the filter says, and stays while it is changed.
  const visible = rows.filter(
    ({ field, reasons }) =>
      filter === "all" || reasons.length > 0 || submission.refusedFields.includes(field),
  );
  return (
    <div className="flex flex-col gap-4">
      <Hints claim={claim} />
      <div className="flex flex-wrap items-center gap-2">
        <Filters rows={rows} filter={filter} onFilter={setFilter} />
        <AcceptUnflagged
          rows={rows}
          decisions={draft.decisions}
          isLocked={submission.isSubmitting}
          onAccept={draft.acceptAll}
        />
      </div>
      <FieldsAndDocument claim={claim} rows={visible} draft={draft} submission={submission} />
      <SubmitBar
        duplicate={claim.likelyDuplicate}
        draft={draft}
        progress={progressText(rows, draft.decisions)}
        submission={submission}
        refusalCount={submission.refusalsFor(draft.decisions).length}
        onSubmit={() => {
          submission.submit(draft.decisions);
        }}
      />
    </div>
  );
}
