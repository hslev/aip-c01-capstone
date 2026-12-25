import { cn } from "cn";
import { useId } from "react";

import { Button } from "@/shared/ui/button";

import type { FieldKey } from "../hooks/use-claim";
import type { FieldDecision, ReviewDecisions, ReviewRow } from "../hooks/use-review";
import type { FieldRefusal } from "../hooks/use-submit-review";
import { FIELD_NAMES } from "./field-names";
import { AsWritten, displayValue, Missing, percent } from "./field-value";
import { REASON_TEXT, refusalText } from "./review-text";
import { ValueEditor } from "./value-editor";

type RowProps = {
  row: ReviewRow;
  decision: FieldDecision | undefined;
  refusal: FieldRefusal | undefined;
  // Whether the document could be read at all.
  wasRead: boolean;
  // Its place in the document is on the screen.
  isShown: boolean;
  isLocked: boolean;
  onDecide: (field: FieldKey, decision: FieldDecision | null) => void;
  onShow: (field: FieldKey) => void;
};

// What the document says, as it says it, and what was typed when the Claim was opened.
function Source({
  row: { field, written, typed, typedInstead },
  wasRead,
  isLocked,
  onDecide,
}: Pick<RowProps, "row" | "wasRead" | "isLocked" | "onDecide">) {
  return (
    <td className="col-span-2 wrap-anywhere before:text-muted-foreground before:content-['As_written:_'] @wide:max-w-56 @wide:py-1.5 @wide:pr-4 @wide:before:content-none">
      <AsWritten field={field} written={written} wasRead={wasRead} />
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
    <th scope="row" className="text-left font-medium @wide:py-1.5 @wide:pr-4">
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
    <td className="col-span-2 @lg:col-span-1 @wide:py-1.5 @wide:pr-4">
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
  const { row, wasRead, decision, isShown, isLocked, onDecide, onShow } = props;
  const { confidence } = row;
  return (
    // An outline, not a background: the small grey text would lose its contrast on one.
    <tr
      className={cn(
        "grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5 border-b py-3 align-top @wide:table-row",
        isShown && "outline-2 outline-offset-1 outline-ring",
      )}
    >
      <FieldName row={row} isShown={isShown} onShow={onShow} />
      <Source row={row} wasRead={wasRead} isLocked={isLocked} onDecide={onDecide} />
      <td className="col-start-2 row-start-1 text-right whitespace-nowrap tabular-nums @wide:py-1.5 @wide:pr-4 @wide:text-left">
        {confidence === null ? <Missing>Unknown</Missing> : percent(confidence)}
      </td>
      <Value {...props} />
      <td className="col-span-2 text-right whitespace-nowrap @lg:col-span-1 @wide:py-1.5">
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
// value to settle on. Where its container is too narrow for five columns, each row is a
// small block of its own, and the headings are left to screen readers.
export function ReviewTable({
  rows,
  decisions,
  refusals,
  shownField,
  ...handlers
}: Pick<RowProps, "wasRead" | "isLocked" | "onDecide" | "onShow"> & {
  rows: readonly ReviewRow[];
  decisions: ReviewDecisions;
  refusals: readonly FieldRefusal[];
  shownField: FieldKey | null;
}) {
  return (
    <table className="block w-full text-left text-sm @wide:table">
      <thead className="sr-only border-b text-muted-foreground @wide:not-sr-only">
        <tr>
          {HEADINGS.map((heading) => (
            <th key={heading} scope="col" className="py-2 pr-4 font-medium last:text-right">
              {heading}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="block @wide:table-row-group">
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
