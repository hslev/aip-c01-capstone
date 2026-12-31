import { cn } from "cn";
import { Fragment, useId, useState } from "react";

import type { DamagedItem, SettlementView } from "../hooks/use-settlement";
import { AddItem } from "./add-item";
import { DamagedItemRow, ITEM_COLUMN_COUNT, type Removal, STAYS_IN_VIEW } from "./damaged-item-row";
import { SheetStatus } from "./sheet-status";
import { sheetTotal } from "./settlement-text";
import { UndoNotice } from "./undo-notice";

const HEADINGS = [
  ["#", "w-8"],
  ["Damaged Item", "px-3"],
  ["Location", "w-52 px-3"],
  ["New cost", "w-40 px-3 text-right"],
  ["Age", "w-28 px-3 text-right"],
] as const;

type Removed = { readonly item: DamagedItem; readonly index: number };

// One item at a time can be asked about, and the last one removed can be put back.
function useRemoval({ removeItem, addItem }: SettlementView) {
  const [askedId, setAskedId] = useState<string | null>(null);
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const [removed, setRemoved] = useState<Removed | null>(null);
  return {
    removed,
    forget: () => {
      setAskedId(null);
    },
    putBack: ({ item, index }: Removed) => {
      addItem(index, item);
      setFocusedId(item.id);
      setRemoved(null);
    },
    of: (item: DamagedItem, index: number): Removal => ({
      isAsked: askedId === item.id,
      takesFocus: focusedId === item.id && askedId === null,
      onAsk: () => {
        setAskedId(item.id);
        setFocusedId(null);
      },
      onKeep: () => {
        setAskedId(null);
        setFocusedId(item.id);
      },
      onRemove: () => {
        removeItem(item.id);
        setAskedId(null);
        setRemoved({ item, index });
      },
    }),
  };
}

function RemovedRow({ removed, onPutBack }: { removed: Removed; onPutBack: () => void }) {
  return (
    <tr className="border-b bg-muted/40">
      <td colSpan={ITEM_COLUMN_COUNT} className="px-3 py-1.5">
        <div className={STAYS_IN_VIEW}>
          <UndoNotice
            text={`Removed "${removed.item.description}".`}
            onUndo={onPutBack}
            takesFocus
          />
        </div>
      </td>
    </tr>
  );
}

function Items({
  items,
  settlement,
  removal,
}: {
  items: readonly DamagedItem[];
  settlement: SettlementView;
  removal: ReturnType<typeof useRemoval>;
}) {
  const { removed } = removal;
  const removedRow = removed !== null && !settlement.isLocked && (
    <RemovedRow
      key={removed.item.id}
      removed={removed}
      onPutBack={() => {
        removal.putBack(removed);
      }}
    />
  );
  return (
    <tbody>
      {items.map((item, index) => (
        <Fragment key={item.id}>
          {index === removed?.index && removedRow}
          <DamagedItemRow
            item={item}
            index={index}
            settlement={settlement}
            removal={removal.of(item, index)}
          />
        </Fragment>
      ))}
      {/* The last row, or another tab made the sheet shorter meanwhile. */}
      {removed !== null && removed.index >= items.length && removedRow}
    </tbody>
  );
}

// The table of what the flood damaged, edited in place. It scrolls sideways by itself
// where the page is too narrow for it.
export function DamagedItems({ settlement }: { settlement: SettlementView }) {
  const headingId = useId();
  const removal = useRemoval(settlement);
  const items = settlement.contents?.items ?? [];
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <h2 id={headingId} className="font-semibold">
        Damaged Items
      </h2>
      {(items.length > 0 || removal.removed !== null) && (
        // Relative, or the heading for screen readers would widen the page and not the table.
        <div className="relative max-lg:overflow-x-auto">
          <table className="w-full table-fixed text-left text-sm max-lg:min-w-[60rem]">
            <thead className="border-b text-muted-foreground">
              <tr>
                {HEADINGS.map(([heading, className]) => (
                  <th key={heading} scope="col" className={cn("py-2 font-medium", className)}>
                    {heading}
                  </th>
                ))}
                <th scope="col" className="w-10">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <Items items={items} settlement={settlement} removal={removal} />
          </table>
        </div>
      )}
      {!settlement.isLocked && (
        <AddItem settlement={settlement} count={items.length} onStart={removal.forget} />
      )}
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t pt-3 text-sm">
        <p>{sheetTotal(items)}</p>
        {!settlement.isLocked && <SheetStatus saving={settlement.saving} />}
      </div>
    </section>
  );
}
