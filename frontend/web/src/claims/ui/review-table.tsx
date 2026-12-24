import { cn } from "cn";
import { useId } from "react";

import { Button } from "@/shared/ui/button";

import type { FieldKey } from "../hooks/use-claim";
import type { FieldDecision, ReviewDecisions, ReviewRow } from "../hooks/use-review";
import type { FieldRefusal } from "../hooks/use-submit-review";
import { FIELD_NAMES } from "./field-names";
import { displayValue, Missing, percent } from "./field-value";
import { REASON_TEXT, refusalText } from "./review-text";
import { ValueEditor } from "./value-editor";

type RowProps = {
  row: ReviewRow;
  decision: FieldDecision | undefined;
  refusal: FieldRefusal | undefined;
  // Its place in the document is on the screen.
  isShown: boolean;
  isLocked: boolean;
  onDecide: (field: FieldKey, decision: FieldDecision | null) => void;
  onShow: (field: FieldKey) => void;
};

// What the document says, as it says it, and what was typed when the Claim was opened.
function Source({
  row: { field, written, typed, typedInstead },
  isLocked,
  onDecide,
}: Pick<RowProps, "row" | "isLocked" | "onDecide">) {
  return (
    <td className="max-w-56 py-1.5 pr-4 break-words">
      {written === null ? (
        <Missing>Not on the page</Missing>
      ) : (
        // A code that only the blueprint wrote, such as `true`, reads better by its name.
        displayValue(field, written)
      )}
      {typed !== null && (
        <div className="text-xs text-muted-foreground">Typed: {displayValue(field, typed)}</div>
      )}
      {typedInstead !== null && (
        // Accepting takes the document's value, so the typed one is a correction.
        <Button
          size="xs"
          variant="outline"
          aria-label={`Keep the typed ${FIELD_NAMES[field]}`}
          disabled={isLocked}
          onClick={() => {
            onDecide(field, { decision: "correct", value: typedInstead });
          }}
        >
          Keep typed
        </Button>
      )}
    </td>
  );
}

function DecisionButton({ row: { field }, decision, isLocked, onDecide }: RowProps) {
  const isDecided = decision !== undefined;
  const verb = isDecided ? "Undo" : "Accept";
  return (
    <Button
      size="xs"
      variant={isDecided ? "ghost" : "outline"}
      aria-label={`${verb} ${FIELD_NAMES[field]}`}
      disabled={isLocked}
      onClick={() => {
        onDecide(field, isDecided ? null : { decision: "accept" });
      }}
    >
      {verb}
    </Button>
  );
}

// Names the row, and shows the field's place in the document.
function FieldName({
  row: { field, isRequired, reasons },
  isShown,
  onShow,
}: Pick<RowProps, "row" | "isShown" | "onShow">) {
  return (
    <th scope="row" className="py-1.5 pr-4 text-left font-medium">
      <button
        type="button"
        aria-pressed={isShown}
        className="rounded-sm text-left underline decoration-dotted underline-offset-4 outline-none hover:decoration-solid focus-visible:ring-[3px] focus-visible:ring-ring/50"
        onClick={() => {
          onShow(field);
        }}
      >
        {FIELD_NAMES[field]}
      </button>
      {isRequired && (
        <span className="text-destructive" title="Required">
          {" *"}
        </span>
      )}
      {reasons.length > 0 && (
        <div className="text-xs font-normal text-muted-foreground">
          {reasons.map((reason) => REASON_TEXT[reason]).join(" · ")}
        </div>
      )}
    </th>
  );
}

function Value({ row, decision, refusal, isLocked, onDecide }: RowProps) {
  const { field } = row;
  const helpId = useId();
  const original = row.value ?? "";
  return (
    <td className="py-1.5 pr-4">
      <ValueEditor
        field={field}
        value={decision?.decision === "correct" ? decision.value : original}
        aria-label={FIELD_NAMES[field]}
        aria-invalid={refusal !== undefined}
        aria-describedby={refusal === undefined ? undefined : helpId}
        disabled={isLocked}
        onChange={(value) => {
          onDecide(field, value === original ? null : { decision: "correct", value });
        }}
      />
      {refusal !== undefined && (
        <p id={helpId} className="mt-1 text-xs text-destructive">
          {refusalText(field, refusal.code)}
        </p>
      )}
    </td>
  );
}

const DECISION_NAMES = { accept: "✓ Accepted", correct: "✓ Corrected" } as const;

function Row(props: RowProps) {
  const { row, decision, isShown, isLocked, onDecide, onShow } = props;
  const { confidence } = row;
  return (
    // An outline, not a background: the small grey text would lose its contrast on one.
    <tr className={cn("border-b align-top", isShown && "outline-2 outline-offset-1 outline-ring")}>
      <FieldName row={row} isShown={isShown} onShow={onShow} />
      <Source row={row} isLocked={isLocked} onDecide={onDecide} />
      <td className="py-1.5 pr-4 whitespace-nowrap tabular-nums">
        {confidence === null ? <Missing>Unknown</Missing> : percent(confidence)}
      </td>
      <Value {...props} />
      <td className="py-1.5 text-right whitespace-nowrap">
        {decision !== undefined && (
          <span className="text-xs">{DECISION_NAMES[decision.decision]}</span>
        )}
        <DecisionButton {...props} />
      </td>
    </tr>
  );
}

const HEADINGS = ["Field", "As written", "Confidence", "Value", "Decision"] as const;

// The fields of a Claim under review, one row each: what was read, how surely, and the
// value to settle on.
export function ReviewTable({
  rows,
  decisions,
  refusals,
  shownField,
  ...handlers
}: Pick<RowProps, "isLocked" | "onDecide" | "onShow"> & {
  rows: readonly ReviewRow[];
  decisions: ReviewDecisions;
  refusals: readonly FieldRefusal[];
  shownField: FieldKey | null;
}) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="border-b text-muted-foreground">
        <tr>
          {HEADINGS.map((heading) => (
            <th key={heading} scope="col" className="py-2 pr-4 font-medium last:text-right">
              {heading}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <Row
            key={row.field}
            row={row}
            decision={decisions[row.field]}
            refusal={refusals.find(({ field }) => field === row.field)}
            isShown={shownField === row.field}
            {...handlers}
          />
        ))}
      </tbody>
    </table>
  );
}
