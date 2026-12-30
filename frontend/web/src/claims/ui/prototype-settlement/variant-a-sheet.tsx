// PROTOTYPE (throwaway), variant A "One sheet": items and decisions share one row, like a
// spreadsheet. Left half is what the Adjuster typed, right half is what was decided.
import { useBlocker } from "@tanstack/react-router";
import { cn } from "cn";
import { ChevronDown, ChevronRight, Pencil, Plus, Trash2, TriangleAlert, X } from "lucide-react";
import { Fragment, type KeyboardEvent, type ReactNode, useState } from "react";
import { createPortal } from "react-dom";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

import { type Item, type Line, money, readNumber, SIDES } from "./model";
import {
  AskControl,
  CITED,
  ClauseRef,
  ClauseText,
  ComparisonText,
  Decision,
  decisionOf,
  draftState,
  FactsFields,
  FailureNotice,
  findField,
  focusField,
  LocationSelect,
  MissingText,
  Notice,
  NumberField,
  OutcomeMark,
  ProblemText,
  proposeLabel,
  RATES_TEXT,
  RowEditContext,
  type RowWay,
  RunProgress,
  Warnings,
  WEAK_TEXT,
} from "./parts";
import { useQuotation, WithPolicyReader } from "./policy-reader";
import { clock, type Sim } from "./use-settlement-sim";

export const NAME = "One sheet";
// A cell looks like text until it is pointed at. Locked, it stays as readable as text.
const CELL =
  "border-transparent bg-transparent shadow-none hover:border-input disabled:opacity-100 dark:bg-transparent";

export function VariantA({ sim, way }: { sim: Sim; way: RowWay }) {
  return (
    <WithPolicyReader sim={sim}>
      {(isReading) => <Sheet sim={sim} way={way} isReading={isReading} />}
    </WithPolicyReader>
  );
}

type NewItem = { description: string; cost: string; age: string; location: Item["location"] };

// Focus moves once the page has changed.
function focusOn(selector: string) {
  requestAnimationFrame(() => {
    document.querySelector<HTMLElement>(selector)?.focus();
  });
}
const focusBar = () => {
  focusOn("[data-bar]");
};
const NEW_DESCRIPTION = '[data-new="description"]';

function Sheet({ sim, way, isReading }: { sim: Sim; way: RowWay; isReading: boolean }) {
  const { settlement } = sim;
  const isStale = sim.isOutdated || (sim.run !== null && sim.latest !== null);
  const [open, setOpen] = useState<ReadonlySet<string>>(
    () => new Set([...Object.keys(sim.drafts), ...(sim.isLocked ? [] : Object.keys(sim.edits))]),
  );
  const setShows = (id: string, shows: boolean) => {
    const others = [...open].filter((o) => o !== id);
    setOpen(new Set(shows ? [...others, id] : others));
  };
  const reveal = (id: string) => {
    setShows(id, true);
    requestAnimationFrame(() => {
      const row = document.querySelector(`[data-row="${id}"]`);
      row?.scrollIntoView({ block: "center" });
      row?.querySelector<HTMLElement>("[data-expand]")?.focus({ preventScroll: true });
    });
  };
  const [newItem, setNewItem] = useState<NewItem>({
    description: "",
    cost: "",
    age: "",
    location: sim.items.at(-1)?.location ?? "living",
  });
  const isTyping = [newItem.description, newItem.cost, newItem.age].some((t) => t.trim() !== "");
  const wasOf = (id: string) => sim.before?.find((l) => l.item.id === id);
  const changedCount =
    settlement?.agent.filter((l) => {
      const was = wasOf(l.item.id);
      return was !== undefined && decisionOf(was) !== decisionOf(l);
    }).length ?? 0;
  return (
    <div className={cn("flex flex-col gap-4 pb-28", isReading && "max-xl:pb-[calc(45svh+8rem)]")}>
      <Warnings warnings={sim.warnings} />
      <section className="rounded-lg border p-4">
        <h2 className="mb-3 text-sm font-semibold">Settlement Facts</h2>
        <FactsFields sim={sim} />
      </section>
      <FailureNotice sim={sim} hasAsk={false} onByHand={focusBar} />
      {sim.run !== null && (
        <Notice tone="plain">
          <RunProgress sim={sim} />
        </Notice>
      )}
      {sim.latest !== null && (
        <section className={cn("flex flex-col gap-2 text-sm", isStale && "text-muted-foreground")}>
          <h2 className="font-semibold">
            Settlement Recommendation {sim.latest.number}
            {sim.latest.note !== "" && (
              <span className="font-normal text-muted-foreground"> · “{sim.latest.note}”</span>
            )}
          </h2>
          {sim.editCount > 0 ? (
            <p className="text-muted-foreground">
              The agent's summary describes its own figures, so it's hidden while you have edits.
            </p>
          ) : (
            <p>{sim.summary ?? "The agent gave no summary this time."}</p>
          )}
          {sim.before !== null && (
            <p>
              {changedCount === 0
                ? `The decisions are the same as in Recommendation ${sim.latest.number - 1}.`
                : `${changedCount} ${changedCount === 1 ? "decision differs" : "decisions differ"} from Recommendation ${sim.latest.number - 1}, marked “Was” below.`}
            </p>
          )}
          {!sim.latest.isGrounded && <Notice>{UNCHECKED_TEXT}</Notice>}
        </section>
      )}
      {sim.isOutdated && sim.run === null && (
        <Notice>
          <strong className="font-medium">Outdated.</strong> Items or facts changed after this was
          asked for. You can read it, but ask again before accepting.
        </Notice>
      )}
      <div className="max-lg:overflow-x-auto">
        <table className="w-full table-fixed text-left text-sm max-lg:min-w-[60rem]">
          <colgroup>
            <col className="w-7" />
            <col />
            <col className="w-44" />
            <col className="w-24" />
            <col className="w-16" />
            {settlement !== null && (
              <>
                <col className="w-36" />
                {/* Beside the Policy there is no room: both move below their neighbour. */}
                {!isReading && (
                  <>
                    <col className="w-20" />
                    <col className="w-24" />
                  </>
                )}
                <col className="w-24" />
              </>
            )}
            <col className={settlement === null ? "w-10" : "w-20"} />
          </colgroup>
          <thead className="sticky top-0 z-10 bg-background align-bottom text-muted-foreground [&_th]:shadow-[inset_0_-1px_0_var(--border)]">
            <tr>
              <th className="py-2 font-medium">#</th>
              <th className="px-3 py-2 font-medium">Damaged Item</th>
              <th className="px-3 py-2 font-medium">Location</th>
              <th className="px-3 py-2 text-right font-medium">New cost</th>
              <th className="px-3 py-2 text-right font-medium">Age</th>
              {settlement !== null && (
                <>
                  <th className="border-l px-3 py-2 font-medium">Outcome</th>
                  {!isReading && (
                    <>
                      <th className="py-2 font-medium">Coverage</th>
                      <th className="py-2 text-right font-medium">Depreciation</th>
                    </>
                  )}
                  <th className="py-2 text-right font-medium">After depreciation</th>
                </>
              )}
              <th>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {sim.items.map((item, i) => (
              <Fragment key={item.id}>
                {sim.removed?.index === i && <RemovedRow sim={sim} isReading={isReading} />}
                <SheetRow
                  item={item}
                  index={i}
                  sim={sim}
                  way={way}
                  line={settlement?.lines.find((l) => l.item.id === item.id)}
                  agent={settlement?.agent.find((l) => l.item.id === item.id)}
                  was={wasOf(item.id)}
                  isReading={isReading}
                  isStale={isStale}
                  shows={open.has(item.id)}
                  onShows={(shows) => {
                    setShows(item.id, shows);
                  }}
                />
              </Fragment>
            ))}
            {sim.removed !== null && sim.removed.index >= sim.items.length && (
              <RemovedRow sim={sim} isReading={isReading} />
            )}
            {!sim.isLocked && (
              <NewRow sim={sim} isReading={isReading} typed={newItem} onType={setNewItem} />
            )}
          </tbody>
          {settlement !== null && (
            <tfoot className={cn(isStale && "text-muted-foreground")}>
              {settlement.totals.map((t) => (
                <TotalRows
                  key={t.side}
                  total={t}
                  hasLeftOut={settlement.leftOut.length > 0}
                  isReading={isReading}
                />
              ))}
            </tfoot>
          )}
        </table>
      </div>
      {settlement !== null && <p className="text-xs text-muted-foreground">{RATES_TEXT}</p>}
      <ActionBar
        sim={sim}
        isReading={isReading}
        isStale={isStale}
        isTyping={isTyping}
        newName={newItem.description.trim()}
        onReveal={reveal}
      />
      <LeaveQuestion sim={sim} isTyping={isTyping} onReveal={reveal} />
    </div>
  );
}

const UNCHECKED_TEXT = "The reasons weren't checked against the Policy.";

// Opens where it can be read: the form can be far below the row's own buttons.
function showDecision(id: string) {
  requestAnimationFrame(() => {
    const decision = document.querySelector(`[data-decision="${id}"]`);
    decision?.scrollIntoView({ block: "nearest" });
    decision?.querySelector<HTMLElement>("select, input")?.focus({ preventScroll: true });
  });
}

// The button that was pressed is gone with its row, or comes back with it.
function focusIn(row: string) {
  focusOn(`[data-row="${row}"] [data-removal]`);
}

// Enter goes down a column, as in a spreadsheet; from the last item to the new one.
function goDown(from: HTMLElement) {
  const column = from.dataset["field"]?.split("-")[0] ?? "";
  const fields = [...document.querySelectorAll<HTMLElement>(`tbody [data-field^="${column}-"]`)];
  (
    fields[fields.indexOf(from) + 1] ?? document.querySelector<HTMLElement>(NEW_DESCRIPTION)
  )?.focus();
}

// Stands where the item was, until the next one is removed or the agent is asked again.
function RemovedRow({ sim, isReading }: { sim: Sim; isReading: boolean }) {
  if (sim.removed === null) return null;
  const { item } = sim.removed;
  return (
    <tr data-row="removed" className="border-b bg-muted/40 text-muted-foreground">
      <td />
      <td colSpan={sim.settlement === null ? 5 : isReading ? 7 : 9} className="px-3 py-2">
        <span role="status">Removed “{item.description}”.</span>{" "}
        <Button
          data-removal
          size="xs"
          variant="outline"
          className="ml-2"
          onClick={() => {
            sim.putBack();
            focusIn(item.id);
          }}
        >
          Undo
        </Button>
      </td>
    </tr>
  );
}

const OWN = "font-medium text-blue-700 dark:text-blue-400";

function SheetRow({
  item,
  index,
  line,
  agent,
  sim,
  way,
  was,
  isReading,
  isStale,
  shows,
  onShows,
}: {
  item: Item;
  index: number;
  line: Line | undefined;
  agent: Line | undefined;
  sim: Sim;
  way: RowWay;
  // The agent's decision the time before.
  was: Line | undefined;
  isReading: boolean;
  isStale: boolean;
  shows: boolean;
  onShows: (shows: boolean) => void;
}) {
  const isEdited = sim.edits[item.id] !== undefined;
  const isEditing = sim.drafts[item.id] !== undefined;
  // The note stays while it is being emptied and typed again.
  const [isNoting, setIsNoting] = useState(false);
  const nth = `, item ${index + 1}`;
  const problemOf = (field: string) => (problem: string | null) => {
    sim.setProblem(field, problem);
  };
  const draft = line === undefined ? null : draftState(line, sim);
  const hasTyped = sim.unsaved.includes(item.id);
  // Opened by the edit, so it closes with it. Opened to read, it stays.
  const [isOpenedToEdit, setIsOpenedToEdit] = useState(false);
  const focusPencil = () => {
    focusOn(`[data-row="${item.id}"] [data-edit]`);
  };
  const focusNotice = () => {
    focusOn(`[data-notice="${item.id}"] button`);
  };
  const closeAfterEdit = () => {
    if (isOpenedToEdit) onShows(false);
    setIsOpenedToEdit(false);
  };
  const cancel = () => {
    sim.cancelEdit(item.id);
    closeAfterEdit();
    if (hasTyped) focusNotice();
    else focusPencil();
  };
  const onSaved = () => {
    closeAfterEdit();
    focusPencil();
  };
  const fold = () => {
    sim.askRemoval(null);
    onShows(false);
    focusPencil();
  };
  const goToForm = () => {
    if (!shows) setIsOpenedToEdit(true);
    onShows(true);
    showDecision(item.id);
  };
  const pressPencil = () => {
    if (!isEditing) {
      if (line === undefined) return;
      sim.startEdit(line);
      goToForm();
    } else if (way === "x") cancel();
    else if (way === "fold" && shows) {
      if (hasTyped) fold();
      else cancel();
    } else {
      sim.askRemoval(null);
      goToForm();
    }
  };
  const isX = isEditing && way === "x";
  const isKept = isEditing && way === "fold" && !shows && hasTyped;
  const verb = sim.isByHand && !isEdited ? "Decide" : "Edit";
  const pencilName = isX
    ? `Cancel ${verb === "Edit" ? "editing" : "deciding"} item ${index + 1}`
    : `${verb} item ${index + 1}${isKept ? ", draft kept" : ""}`;
  const notices =
    line === undefined || sim.isLocked || sim.isOutdated || sim.run !== null
      ? []
      : [
          ...(sim.discarded[item.id] === undefined
            ? []
            : [
                {
                  text: "Your typing was discarded.",
                  undo: () => {
                    sim.undoDiscard(item.id);
                    goToForm();
                  },
                },
              ]),
          ...(sim.undo[item.id] === undefined
            ? []
            : [
                {
                  text: sim.isByHand
                    ? "Your decision was cleared."
                    : "Back to the agent's decision.",
                  undo: () => {
                    sim.undoReset(item.id);
                    focusPencil();
                  },
                },
              ]),
        ];
  const collapse = (e: KeyboardEvent) => {
    if (e.key !== "Escape") return;
    // Escape would leave the Claim; here it at most closes the row.
    e.stopPropagation();
    if (isEditing) {
      if (!hasTyped) cancel();
      else if (way === "fold") fold();
      // Typed text isn't dropped by a key; Enter then does it.
      else focusOn(`[data-cancel="${item.id}"]`);
      return;
    }
    if (!shows) return;
    onShows(false);
    focusOn(`[data-row="${item.id}"] [data-expand]`);
  };
  const isRemoving = sim.asksRemoval === item.id && !sim.isLocked;
  const changed = sim.changed(item.id);
  const isAtFault = sim.failure?.itemId === item.id;
  const wasCovered = agent?.outcome === "covered";
  const isCovered = line?.outcome === "covered";
  const taken = isCovered && line.depreciation > 0 ? money(-line.depreciation) : null;
  const isOff = (sim.isOutdated || sim.run !== null) && !isEditing;
  const muted = isStale && "text-muted-foreground";
  return (
    <>
      <tr
        data-row={item.id}
        onKeyDown={collapse}
        className={cn(
          "border-b align-top",
          (isAtFault || isRemoving) && "bg-destructive/10",
          isRemoving && "border-b-0",
        )}
      >
        <td className="py-1.5 text-muted-foreground tabular-nums">{index + 1}</td>
        <td>
          <textarea
            aria-label={`Description${nth}`}
            rows={1}
            className="block field-sizing-content w-full resize-none rounded-md border border-transparent bg-transparent px-3 py-1.5 outline-none hover:border-input focus-visible:border-ring"
            disabled={sim.isLocked}
            value={item.description}
            onChange={(e) => {
              sim.setItem(item.id, { description: e.target.value });
            }}
          />
          {(line === undefined || shows || isNoting || item.condition !== "") &&
            !(sim.isLocked && item.condition === "") && (
              <Input
                aria-label={`Condition note${nth}`}
                data-field={`condition-${item.id}`}
                onFocus={() => {
                  setIsNoting(true);
                }}
                onBlur={() => {
                  setIsNoting(false);
                }}
                placeholder="Condition note (optional)"
                className={cn(CELL, "h-6 text-xs text-muted-foreground md:text-xs")}
                disabled={sim.isLocked}
                value={item.condition}
                onChange={(e) => {
                  sim.setItem(item.id, { condition: e.target.value });
                }}
              />
            )}
        </td>
        <td>
          <LocationSelect
            className={cn(CELL, "pr-7")}
            disabled={sim.isLocked}
            value={item.location}
            onChange={(location) => {
              sim.setItem(item.id, { location });
            }}
          />
        </td>
        <td>
          <NumberField
            label={`New cost${nth}`}
            kind="cost"
            field={`cost-${item.id}`}
            onProblem={problemOf(`cost-${item.id}`)}
            onEnter={goDown}
            className={CELL}
            prefix="$"
            disabled={sim.isLocked}
            value={item.cost}
            onChange={(cost) => {
              if (cost !== null) sim.setItem(item.id, { cost });
            }}
          />
        </td>
        <td>
          <NumberField
            label={`Age in years${nth}`}
            kind="age"
            onProblem={problemOf(`age-${item.id}`)}
            onEnter={goDown}
            field={`age-${item.id}`}
            className={cn(CELL, line?.missing.includes("Age") === true && "border-amber-500")}
            disabled={sim.isLocked}
            value={item.age}
            onChange={(age) => {
              sim.setItem(item.id, { age });
            }}
          />
        </td>
        {sim.settlement !== null &&
          (line === undefined ? (
            <td colSpan={isReading ? 2 : 4} className="border-l px-3 py-1.5 text-muted-foreground">
              New: not judged yet
            </td>
          ) : (
            <>
              <td className="border-l px-3 py-1.5">
                <OutcomeMark outcome={line.outcome} isMuted={isStale} />
                <div className="text-xs text-muted-foreground">
                  {isReading && isCovered && <div>{SIDES[line.side]}</div>}
                  {isEditing && <div className={OWN}>Editing</div>}
                  {isEdited && !isEditing && (
                    <div className={OWN}>{sim.isByHand ? "Decided by you" : "Edited"}</div>
                  )}
                  {line.isByRule && <div>Set by a rule</div>}
                  {changed === "changed" && <div>Item changed since</div>}
                  {!isEdited &&
                    was !== undefined &&
                    agent !== undefined &&
                    decisionOf(was) !== decisionOf(agent) && <div>Was {decisionOf(was)}</div>}
                  {line.isWeak && (
                    <div className="text-amber-700 dark:text-amber-400">Check the clauses</div>
                  )}
                  {line.missing.length > 0 && (
                    <MissingText
                      line={line}
                      onFind={(fact) => {
                        findField(item.id, fact);
                      }}
                    />
                  )}
                </div>
              </td>
              {!isReading && (
                <>
                  <td className={cn("py-1.5", muted)}>{isCovered && SIDES[line.side]}</td>
                  <td className={cn("py-1.5 text-right tabular-nums", muted)}>{taken}</td>
                </>
              )}
              <td className={cn("py-1.5 text-right font-medium tabular-nums", muted)}>
                {isCovered ? money(line.net) : "—"}
                {isReading && taken !== null && (
                  <div className="text-xs font-normal text-muted-foreground">{taken}</div>
                )}
                {isEdited && agent !== undefined && agent.net !== line.net && !sim.isByHand && (
                  <div className="text-xs font-normal text-muted-foreground">
                    {wasCovered ? <s>{money(agent.net)}</s> : "was —"}
                  </div>
                )}
              </td>
            </>
          ))}
        <td className="py-1">
          <div className="flex justify-end">
            {!sim.isLocked && (
              <>
                {line !== undefined && (
                  // A button that is off shows no title of its own.
                  <span title={isOff ? "Ask again before editing" : isX ? pencilName : undefined}>
                    <Button
                      size="icon-xs"
                      variant="ghost"
                      data-edit
                      className={cn(
                        "relative",
                        isEditing && !isX && "text-blue-700 dark:text-blue-400",
                        isEditing && !isX && !isKept && "bg-blue-600/10",
                      )}
                      aria-label={pencilName}
                      aria-expanded={way === "fold" ? isEditing && shows : undefined}
                      aria-pressed={way === "strip" ? isEditing : undefined}
                      // An Outdated decision is asked for again, not edited; an open form can still be reached.
                      disabled={isOff}
                      onClick={(e) => {
                        // A double click would open the form and shut it again.
                        if (e.detail > 1) return;
                        pressPencil();
                      }}
                    >
                      {isX ? <X aria-hidden className="size-4!" /> : <Pencil aria-hidden />}
                      {isKept && (
                        <span
                          aria-hidden
                          className="absolute top-0 right-0 size-2 rounded-full bg-blue-600 dark:bg-blue-400"
                        />
                      )}
                    </Button>
                  </span>
                )}
                <Button
                  size="icon-xs"
                  variant="ghost"
                  data-removal
                  aria-label={`Remove item ${index + 1}`}
                  aria-expanded={isRemoving}
                  className="hover:bg-destructive/10 hover:text-destructive aria-expanded:bg-destructive/10 aria-expanded:text-destructive"
                  onClick={() => {
                    sim.askRemoval(isRemoving ? null : item.id);
                  }}
                >
                  <Trash2 aria-hidden />
                </Button>
              </>
            )}
            {line !== undefined && (
              <Button
                size="icon-xs"
                variant="ghost"
                aria-expanded={shows}
                data-expand
                aria-label={`Details of item ${index + 1}`}
                onClick={() => {
                  // Anything else than an answer takes the removal question back.
                  sim.askRemoval(null);
                  setIsOpenedToEdit(false);
                  onShows(!shows);
                }}
              >
                {shows ? <ChevronDown aria-hidden /> : <ChevronRight aria-hidden />}
              </Button>
            )}
          </div>
        </td>
      </tr>
      {isRemoving && (
        <tr className="border-b bg-destructive/10">
          <td />
          <td colSpan={sim.settlement === null ? 5 : isReading ? 7 : 9} className="px-3 pb-2.5">
            <div
              role="alertdialog"
              aria-label={`Remove item ${index + 1}?`}
              aria-describedby={`remove-${item.id}`}
              className="flex flex-wrap items-center justify-end gap-2"
              onKeyDown={(e) => {
                if (e.key !== "Escape") return;
                // Escape would leave the Claim.
                e.stopPropagation();
                sim.askRemoval(null);
                focusIn(item.id);
              }}
            >
              <p id={`remove-${item.id}`} className="mr-2 text-destructive">
                <strong className="font-medium">Are you sure?</strong> This removes “
                {item.description}”
                {(isEdited || isEditing || notices.length > 0) && " and your edit"}.
                {line !== undefined &&
                  !sim.isByHand &&
                  !sim.isOutdated &&
                  " You'll have to ask the agent again."}
              </p>
              <Button
                // The safe answer is the one that Enter gives.
                autoFocus
                size="xs"
                variant="outline"
                onClick={() => {
                  sim.askRemoval(null);
                  focusIn(item.id);
                }}
              >
                Keep
              </Button>
              <Button
                size="xs"
                className="bg-destructive text-white hover:bg-destructive/90"
                onClick={() => {
                  sim.removeItem(item.id);
                  focusIn("removed");
                }}
              >
                Remove
              </Button>
            </div>
          </td>
        </tr>
      )}
      {!isRemoving && (notices.length > 0 || (way === "strip" && draft !== null)) && (
        <tr className="border-b bg-muted/40 text-muted-foreground" onKeyDown={collapse}>
          <td />
          <td colSpan={isReading ? 7 : 9} className="px-3 py-1.5">
            <div className="flex flex-col items-end gap-1.5">
              {way === "strip" && draft !== null && (
                <div className="flex flex-wrap items-center justify-end gap-2">
                  <p className="mr-2 text-xs" aria-live="polite">
                    <span className={OWN}>Editing.</span> {draft.text}
                  </p>
                  <Button size="xs" variant="outline" data-cancel={item.id} onClick={cancel}>
                    Cancel
                  </Button>
                  <Button
                    size="xs"
                    disabled={draft.problem !== null}
                    onClick={() => {
                      sim.saveEdit(item.id);
                      onSaved();
                    }}
                  >
                    Save
                  </Button>
                </div>
              )}
              {notices.map(({ text, undo }) => (
                <p key={text} data-notice={item.id} className="flex items-center gap-2">
                  <span role="status">{text}</span>
                  <Button size="xs" variant="outline" aria-label={`Undo: ${text}`} onClick={undo}>
                    Undo
                  </Button>
                </p>
              ))}
            </div>
          </td>
        </tr>
      )}
      {shows && line !== undefined && agent !== undefined && (
        <tr className="border-b bg-muted/40" onKeyDown={collapse}>
          <td />
          <td colSpan={isReading ? 7 : 9} className="p-3">
            <div
              className={cn(
                "grid gap-6 max-lg:sticky max-lg:left-3 max-lg:w-[calc(100vw-5rem)]",
                isEditing || isEdited ? "lg:grid-cols-2" : "max-w-3xl",
              )}
            >
              <Why line={agent} sim={sim} />
              <RowEditContext
                value={{
                  way,
                  onStart: () => {
                    showDecision(item.id);
                  },
                  onCancel: cancel,
                  onSaved,
                  onReset: focusNotice,
                }}
              >
                {/* The pencil in the row starts an edit; until then the reasons have the room. */}
                {(isEditing || isEdited) && <Decision line={line} agent={agent} sim={sim} />}
              </RowEditContext>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function Why({ line, sim }: { line: Line; sim: Sim }) {
  const { quoted, isCited, pick, quotation } = useQuotation({}, line.clauses);
  if (sim.isByHand)
    return <p className="text-muted-foreground">No recommendation for this item.</p>;
  const isOverruled = sim.edits[line.item.id] ?? sim.drafts[line.item.id];
  return (
    <div className="flex flex-col gap-2">
      {isOverruled !== undefined && (
        <h3 className="text-xs font-medium text-muted-foreground">The agent's reasoning</h3>
      )}
      <p>{line.reason}</p>
      {line.outcome === "undetermined" && (
        <p>
          <MissingText line={line} />
        </p>
      )}
      {line.isWeak && <Notice>{WEAK_TEXT}</Notice>}
      <div className="flex flex-wrap gap-1.5">
        {line.clauses.map((id) => (
          <Button
            key={id}
            size="xs"
            variant={quoted === id ? "secondary" : "outline"}
            aria-expanded={quoted === id}
            className={cn("font-mono", isCited(id) && CITED)}
            onClick={(e) => {
              pick(id, e.currentTarget);
            }}
          >
            {id}
          </Button>
        ))}
      </div>
      {quoted !== null && <ClauseText id={quoted} others={line.clauses} {...quotation} />}
      {line.how !== "" && (
        <div className="text-xs text-muted-foreground">
          {line.how} {line.howClause !== null && <ClauseRef id={line.howClause} />}
        </div>
      )}
    </div>
  );
}

// The next item: type, Tab across, Enter adds it and starts another. What is typed belongs to
// the sheet, which knows about it when the Adjuster asks or leaves.
function NewRow({
  sim,
  isReading,
  typed,
  onType,
}: {
  sim: Sim;
  isReading: boolean;
  typed: NewItem;
  onType: (typed: NewItem) => void;
}) {
  const [hasTried, setHasTried] = useState(false);
  const cost = readNumber(typed.cost, "cost");
  const age = readNumber(typed.age, "age");
  const problems = {
    description: typed.description.trim() === "" ? "Say what was damaged" : null,
    cost: cost.problem,
    age: age.problem,
  };
  const keys = ["description", "cost", "age"] as const;
  const add = () => {
    const wrong = keys.find((key) => problems[key] !== null);
    if (wrong !== undefined || cost.value === null) {
      setHasTried(true);
      focusOn(`[data-new="${wrong ?? "cost"}"]`);
      return;
    }
    sim.addItem({
      description: typed.description.trim(),
      location: typed.location,
      cost: cost.value,
      age: age.value,
      condition: "",
    });
    setHasTried(false);
    onType({ ...typed, description: "", cost: "", age: "" });
    focusOn(NEW_DESCRIPTION);
  };
  const first = hasTried ? keys.find((key) => problems[key] !== null) : undefined;
  const input = (key: (typeof keys)[number], label: string, className?: string) => (
    <span className="relative block">
      <Input
        data-new={key}
        aria-label={`New item: ${label === "$" ? "New cost" : label}`}
        aria-invalid={first === key}
        placeholder={label}
        className={cn("h-8", className)}
        value={typed[key]}
        onChange={(e) => {
          onType({ ...typed, [key]: e.target.value });
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") add();
        }}
      />
      {first === key && <ProblemText>{problems[key] ?? ""}</ProblemText>}
    </span>
  );
  return (
    <tr className="border-b">
      <td className="text-muted-foreground">+</td>
      <td className="py-1.5 pr-1">{input("description", "Add an item: what and how many")}</td>
      <td className="pr-1">
        <LocationSelect
          className="pr-7 pl-2"
          value={typed.location}
          onChange={(location) => {
            onType({ ...typed, location });
          }}
        />
      </td>
      <td className="pr-1">{input("cost", "$", "text-right")}</td>
      <td>{input("age", "Age", "text-right")}</td>
      <td colSpan={sim.settlement === null ? 1 : isReading ? 3 : 5} className="px-2">
        <Button size="icon-xs" variant="outline" aria-label="Add this item" onClick={add}>
          <Plus aria-hidden />
        </Button>
      </td>
    </tr>
  );
}

function TotalRows({
  total,
  hasLeftOut,
  isReading,
}: {
  total: NonNullable<Sim["settlement"]>["totals"][number];
  hasLeftOut: boolean;
  isReading: boolean;
}) {
  const row = "text-right tabular-nums";
  return (
    <>
      <tr>
        <td colSpan={5} className="pt-4 pr-3 text-right">
          <ComparisonText total={total} isIncomplete={hasLeftOut} />
        </td>
        <td colSpan={isReading ? 1 : 3} className="border-l px-3 pt-4 font-medium">
          {SIDES[total.side]}, {total.count} covered
        </td>
        <td className={cn(row, "pt-4")}>{money(total.cost - total.depreciation)}</td>
        <td />
      </tr>
      {total.reductions.map((r) => (
        <tr key={r.label} className="text-muted-foreground">
          <td colSpan={5} />
          <td colSpan={isReading ? 1 : 3} className="border-l px-3">
            {r.label} <ClauseRef id={r.clause} />
          </td>
          <td className={row}>{money(-r.amount)}</td>
          <td />
        </tr>
      ))}
      <tr>
        <td colSpan={5} />
        <td colSpan={isReading ? 1 : 3} className="border-l px-3 font-medium">
          {total.missing.length > 0 ? `Needs: ${total.missing.join(", ")}` : "Payable"}
        </td>
        <td className={cn(row, "border-t font-semibold")}>
          {total.payable === null ? "?" : money(total.payable)}
        </td>
        <td />
      </tr>
    </>
  );
}

// What still needs a look before proposing. Each button goes from one place to the next.
function useChecks(sim: Sim, onReveal: (id: string) => void) {
  const [turns, setTurns] = useState<Record<string, number>>({});
  const lines = sim.settlement?.lines ?? [];
  const blanks = sim.settlement?.totals.flatMap((t) => t.missing) ?? [];
  const weak = lines.filter((l) => l.isWeak && sim.edits[l.item.id] === undefined);
  const open = lines.filter((l) => l.outcome === "undetermined");
  const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  const checks: { key: string; text: string; stops: (() => void)[]; isNeeded: boolean }[] = [
    {
      key: "fields",
      text: plural(Object.keys(sim.problems).length, "field to correct", "fields to correct"),
      stops: Object.keys(sim.problems).map((field) => () => {
        focusField(field);
      }),
      isNeeded: true,
    },
    {
      key: "blanks",
      text: blanks.length === 1 ? `${blanks[0]} is blank` : `${blanks.length} facts are blank`,
      stops: blanks.map((fact) => () => {
        findField("", fact);
      }),
      isNeeded: true,
    },
    {
      key: "open",
      text: `${open.length} Undetermined`,
      stops: open.map((l) => () => {
        const [fact] = l.missing;
        if (fact === undefined) onReveal(l.item.id);
        else findField(l.item.id, fact);
      }),
      isNeeded: true,
    },
    {
      key: "weak",
      text: plural(weak.length, "reason to check", "reasons to check"),
      stops: weak.map((l) => () => {
        onReveal(l.item.id);
      }),
      isNeeded: false,
    },
    {
      key: "warnings",
      text: plural(sim.warnings.length, "warning", "warnings"),
      stops:
        sim.warnings.length === 0
          ? []
          : [
              () => {
                focusField("warnings");
              },
            ],
      isNeeded: false,
    },
  ];
  return checks
    .filter((c) => c.stops.length > 0)
    .map(({ key, text, stops, isNeeded }) => ({
      key,
      text,
      isNeeded,
      go: () => {
        const turn = (turns[key] ?? 0) % stops.length;
        setTurns({ ...turns, [key]: turn + 1 });
        stops[turn]?.();
      },
    }));
}

const LINK = "underline decoration-dotted underline-offset-4 hover:decoration-solid";

// Stays in view, like the submit bar of the Review.
function ActionBar({
  sim,
  isReading,
  isStale,
  isTyping,
  newName,
  onReveal,
}: {
  sim: Sim;
  isReading: boolean;
  isStale: boolean;
  isTyping: boolean;
  newName: string;
  onReveal: (id: string) => void;
}) {
  const { settlement, run } = sim;
  const checks = useChecks(sim, onReveal);
  const askProblem =
    sim.askProblem ??
    (isTyping ? `${newName === "" ? "The new item" : `“${newName}”`} isn't added yet` : null);
  const drafts = Object.keys(sim.drafts);
  let status: ReactNode = null;
  if (sim.isLocked) status = "Settlement Proposed. Items and facts are locked.";
  else if (run !== null)
    status = (
      <span className="flex items-center gap-2">
        <span
          aria-hidden
          className="size-4 animate-spin rounded-full border-2 border-muted-foreground border-t-transparent"
        />
        Preparing recommendation {(sim.latest?.number ?? 0) + 1}…{" "}
        <span aria-hidden className="tabular-nums">
          {clock(run.seconds)}
        </span>
      </span>
    );
  else if (askProblem !== null && (settlement === null || sim.isOutdated || isTyping))
    status = askProblem;
  else if (sim.isOutdated) status = "Items or facts changed. Ask again first.";
  else if (settlement === null)
    status = sim.items.length > 0 && sim.openFacts.length > 0 && (
      <>
        Not filled in:{" "}
        {sim.openFacts.map(({ name, field }, i) => (
          <Fragment key={field}>
            {i > 0 && ", "}
            <button
              type="button"
              className={LINK}
              onClick={() => {
                focusField(field);
              }}
            >
              {name}
            </button>
          </Fragment>
        ))}
      </>
    );
  else if (drafts.length > 0)
    status = (
      <button
        type="button"
        className={LINK}
        onClick={() => {
          const id = drafts[0] ?? "";
          onReveal(id);
          showDecision(id);
        }}
      >
        Save or cancel {drafts.length === 1 ? "your open edit" : `${drafts.length} open edits`}
      </button>
    );
  const hasChecks = settlement !== null && !isStale && !sim.isLocked && run === null;
  return (
    <div className="fixed inset-x-0 bottom-12 z-40 border-y bg-background/95 backdrop-blur">
      <div
        data-bar
        tabIndex={-1}
        role="region"
        aria-label="Settlement"
        className={cn(
          "mx-auto flex min-h-14 flex-wrap items-center justify-end gap-x-4 gap-y-2 px-6 py-2.5 text-sm outline-none",
          isReading ? "max-w-[95rem]" : "max-w-6xl",
        )}
      >
        {sim.asksProposal && sim.canPropose ? (
          <ProposeQuestion sim={sim} />
        ) : (
          <>
            {settlement === null ? (
              <span className="mr-auto">
                {sim.items.length} of at most 30 items ·{" "}
                {money(sim.items.reduce((n, i) => n + i.cost, 0))} to replace
              </span>
            ) : (
              <span className={cn("mr-auto", isStale && "text-muted-foreground")}>
                {isStale && (sim.isOutdated ? "Outdated total " : "Previous total ")}
                <strong
                  className={cn("text-lg tabular-nums", isStale ? "font-normal" : "font-semibold")}
                >
                  {settlement.payable === null ? "No total yet" : money(settlement.payable)}
                </strong>
                {settlement.payable !== null && !isStale && (
                  <span className="ml-2 text-muted-foreground max-xl:hidden">{split(sim)}</span>
                )}
              </span>
            )}
            <div className="flex flex-wrap items-center gap-2">
              <span role="status" className="text-muted-foreground empty:hidden">
                {status}
              </span>
              {hasChecks &&
                checks.map((c) => (
                  <Button
                    key={c.key}
                    size="sm"
                    variant="ghost"
                    className={cn(
                      "px-2 text-amber-700 dark:text-amber-400",
                      c.isNeeded && "font-semibold",
                    )}
                    onClick={c.go}
                  >
                    <TriangleAlert aria-hidden /> {c.text}
                  </Button>
                ))}
            </div>
            {/* One group, so a full bar never parts the two answers. */}
            <div className="flex flex-wrap items-center justify-end gap-x-4 gap-y-2 empty:hidden">
              {!(sim.isByHand && sim.askProblem !== null) && (
                <AskControl
                  sim={sim}
                  isProminent={settlement === null || sim.isOutdated}
                  problem={askProblem}
                  onAsk={focusBar}
                />
              )}
              {settlement !== null && !sim.isLocked && !sim.isOutdated && run === null && (
                <Button
                  size="sm"
                  data-propose
                  disabled={!sim.canPropose || isTyping}
                  onClick={() => {
                    sim.askProposal(true);
                  }}
                >
                  {proposeLabel(sim)}
                </Button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function split(sim: Sim): string {
  return (sim.settlement?.totals ?? [])
    .map((t) => `${SIDES[t.side]} ${money(t.payable ?? 0)}`)
    .join(" · ");
}

// The last look before the Claim locks: what is proposed, and what is still in doubt.
function ProposeQuestion({ sim }: { sim: Sim }) {
  const { settlement } = sim;
  if (settlement === null) return null;
  const weak = settlement.lines.filter((l) => l.isWeak).length;
  const doubts = [
    ...(weak > 0
      ? [`${weak} ${weak === 1 ? "reason" : "reasons"} may not be supported by the cited clauses.`]
      : []),
    ...(sim.warnings.length > 0
      ? [`Warnings: ${sim.warnings.map((w) => w.title.toLowerCase()).join(", ")}.`]
      : []),
    ...(sim.latest?.isGrounded === false && !sim.isByHand ? [UNCHECKED_TEXT] : []),
  ];
  const goBack = () => {
    sim.askProposal(false);
    focusOn("[data-propose]");
  };
  return (
    <div
      role="alertdialog"
      aria-label="Propose this settlement?"
      aria-describedby="propose-what"
      className="flex w-full flex-wrap items-center gap-x-4 gap-y-2"
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        // Escape would leave the Claim.
        e.stopPropagation();
        goBack();
      }}
    >
      <div id="propose-what" className="min-w-64 flex-1">
        <p>
          <strong className="font-semibold">Propose {money(settlement.payable ?? 0)}?</strong>{" "}
          {split(sim)}
          {sim.editCount > 0 &&
            !sim.isByHand &&
            `, with ${sim.editCount} ${sim.editCount === 1 ? "edit" : "edits"} of yours`}
          . Items and facts will be locked.
        </p>
        {doubts.length > 0 && (
          <p className="text-amber-700 dark:text-amber-400">{doubts.join(" ")}</p>
        )}
      </div>
      {/* The safe answer is the one that Enter gives. */}
      <Button autoFocus size="sm" variant="outline" onClick={goBack}>
        Go back
      </Button>
      <Button
        size="sm"
        onClick={() => {
          sim.propose();
          focusBar();
        }}
      >
        Propose settlement
      </Button>
    </div>
  );
}

// Every way out of the Claim goes through the router: links, Back, Escape, j and k.
function LeaveQuestion({
  sim,
  isTyping,
  onReveal,
}: {
  sim: Sim;
  isTyping: boolean;
  onReveal: (id: string) => void;
}) {
  const [id] = sim.unsaved;
  const isUnsaved = id !== undefined || isTyping;
  const leaving = useBlocker({
    withResolver: true,
    enableBeforeUnload: false,
    shouldBlockFn: ({ current, next }) => {
      const claimIn = (search: { open?: unknown }) => search.open;
      return (
        isUnsaved &&
        (current.pathname !== next.pathname || claimIn(current.search) !== claimIn(next.search))
      );
    },
  });
  if (leaving.status !== "blocked") return null;
  const name = sim.items.find((i) => i.id === id)?.description ?? "";
  const stay = () => {
    leaving.reset();
    if (id === undefined) {
      focusOn(NEW_DESCRIPTION);
      return;
    }
    onReveal(id);
    showDecision(id);
  };
  // Over the bar, and there from the other steps too, where the bar isn't.
  return createPortal(
    <div
      role="alertdialog"
      aria-label="Leave without saving?"
      aria-describedby="leave-what"
      className="fixed inset-x-0 bottom-12 z-50 border-y border-amber-500/60 bg-background shadow-lg"
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.nativeEvent.stopImmediatePropagation();
        stay();
      }}
    >
      <div className="mx-auto flex min-h-14 max-w-6xl flex-wrap items-center gap-4 px-6 py-2.5 text-sm">
        <p id="leave-what" className="flex-1">
          <strong className="font-semibold">Leave this Claim?</strong>{" "}
          {id === undefined
            ? "The new item isn't added yet and will be lost."
            : `Your edit of “${name}” isn't saved and will be lost.`}
        </p>
        <Button autoFocus size="sm" variant="outline" onClick={stay}>
          Keep editing
        </Button>
        <Button size="sm" variant="destructive" onClick={leaving.proceed}>
          Leave without saving
        </Button>
      </div>
    </div>,
    document.body,
  );
}
