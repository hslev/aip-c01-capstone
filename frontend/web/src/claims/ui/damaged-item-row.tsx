import { cn } from "cn";
import { Trash2 } from "lucide-react";
import { useId } from "react";

import { Button } from "@/shared/ui/button";

import {
  type DamagedItem,
  type ItemField,
  parseItemField,
  type SettlementView,
} from "../hooks/use-settlement";
import { ITEM_HELP, LOCATION_NAMES, money } from "./settlement-text";
import { SheetInput, SheetSelect, takeFocus, useHelp, useOwnEscape } from "./sheet-field";

export const ITEM_COLUMN_COUNT = 6;

// What spans the table stays on the screen while the table scrolls sideways below it.
export const STAYS_IN_VIEW = "max-lg:sticky max-lg:left-3 max-lg:w-[calc(100vw-5rem)]";

// A cell reads like text until somebody comes near it.
const CELL = "border-transparent bg-transparent shadow-none hover:border-input dark:bg-transparent";

type RowProps = {
  readonly item: DamagedItem;
  readonly index: number;
  readonly settlement: SettlementView;
};

function textOf(value: string | number | null): string {
  return value === null ? "" : String(value);
}

function useCell({ item, index, settlement }: RowProps, field: ItemField) {
  const value = item[field];
  return {
    value: field === "replacement_cost_cents" ? money(item.replacement_cost_cents) : textOf(value),
    help: ITEM_HELP[field],
    isRefused: settlement.saving.refused.includes(`/items/${index}/${field}`),
    onFinish: (typed: string): boolean => {
      const parsed = parseItemField(field, typed);
      if (parsed.ok && parsed.value !== value) {
        settlement.changeItem(item.id, field, parsed.value);
      }
      return parsed.ok;
    },
  };
}

function LocationCell(props: RowProps) {
  const { value, help, isRefused, onFinish } = useCell(props, "location");
  const { control, message } = useHelp(help, isRefused);
  return (
    <>
      <SheetSelect
        aria-label={`Location, item ${props.index + 1}`}
        className={cn(CELL, "pr-8")}
        names={LOCATION_NAMES}
        value={value}
        onChange={(event) => {
          onFinish(event.currentTarget.value);
        }}
        {...control}
      />
      {message}
    </>
  );
}

function EditableCells(props: RowProps) {
  const nth = `, item ${props.index + 1}`;
  return (
    <>
      <td className="py-1">
        <SheetInput
          aria-label={`Description${nth}`}
          isMultiline
          className={CELL}
          {...useCell(props, "description")}
        />
        <SheetInput
          aria-label={`Condition note${nth}`}
          placeholder="Condition note (optional)"
          className={cn(CELL, "h-6 text-xs text-muted-foreground md:text-xs")}
          {...useCell(props, "condition_note")}
        />
      </td>
      <td className="py-1">
        <LocationCell {...props} />
      </td>
      <td className="py-1">
        <SheetInput
          aria-label={`New cost${nth}`}
          inputMode="decimal"
          className={cn(CELL, "text-right tabular-nums")}
          {...useCell(props, "replacement_cost_cents")}
        />
      </td>
      <td className="py-1">
        <SheetInput
          aria-label={`Age in years${nth}`}
          inputMode="numeric"
          className={cn(CELL, "text-right tabular-nums")}
          {...useCell(props, "age_years")}
        />
      </td>
    </>
  );
}

function ReadableCells({ item }: { item: DamagedItem }) {
  return (
    <>
      <td className="px-3 py-2 wrap-anywhere whitespace-pre-line">
        {item.description}
        {item.condition_note !== null && (
          <span className="block text-xs text-muted-foreground">{item.condition_note}</span>
        )}
      </td>
      <td className="px-3 py-2">{LOCATION_NAMES[item.location]}</td>
      <td className="px-3 py-2 text-right tabular-nums">{money(item.replacement_cost_cents)}</td>
      <td className="px-3 py-2 text-right tabular-nums">{item.age_years}</td>
    </>
  );
}

function RemovalQuestion({
  item,
  number,
  onKeep,
  onRemove,
}: {
  item: DamagedItem;
  number: number;
  onKeep: () => void;
  onRemove: () => void;
}) {
  const textId = useId();
  const ref = useOwnEscape<HTMLDivElement>(onKeep);
  return (
    <tr className="border-b bg-destructive/10">
      <td colSpan={ITEM_COLUMN_COUNT} className="px-3 pb-2.5">
        <div
          ref={ref}
          role="alertdialog"
          tabIndex={-1}
          aria-label={`Remove item ${number}?`}
          aria-describedby={textId}
          className={cn("flex flex-wrap items-center justify-end gap-2", STAYS_IN_VIEW)}
        >
          <p id={textId} className="mr-2">
            <strong className="font-medium">Are you sure?</strong>{" "}
            {`This removes "${item.description}".`}
          </p>
          {/* The safe answer is the one that Enter gives. */}
          <Button ref={takeFocus} size="xs" variant="outline" onClick={onKeep}>
            Keep
          </Button>
          <Button size="xs" variant="destructive" onClick={onRemove}>
            Remove
          </Button>
        </div>
      </td>
    </tr>
  );
}

export type Removal = {
  readonly isAsked: boolean;
  // It was just kept or put back, so the keyboard goes on from here.
  readonly takesFocus: boolean;
  readonly onAsk: () => void;
  readonly onKeep: () => void;
  readonly onRemove: () => void;
};

export function DamagedItemRow({ removal, ...props }: RowProps & { removal: Removal }) {
  const { item, index, settlement } = props;
  const { isLocked } = settlement;
  const isAsked = removal.isAsked && !isLocked;
  return (
    <>
      <tr className={cn("align-top", isAsked ? "bg-destructive/10" : "border-b")}>
        <td className="py-2.5 text-muted-foreground tabular-nums">{index + 1}</td>
        {isLocked ? <ReadableCells item={item} /> : <EditableCells {...props} />}
        <td className="py-1.5 text-right">
          {!isLocked && (
            <Button
              ref={removal.takesFocus ? takeFocus : undefined}
              size="icon-xs"
              variant="ghost"
              aria-label={`Remove item ${index + 1}`}
              aria-expanded={isAsked}
              onClick={isAsked ? removal.onKeep : removal.onAsk}
            >
              <Trash2 aria-hidden />
            </Button>
          )}
        </td>
      </tr>
      {isAsked && (
        <RemovalQuestion
          item={item}
          number={index + 1}
          onKeep={removal.onKeep}
          onRemove={removal.onRemove}
        />
      )}
    </>
  );
}
