// PROTOTYPE (throwaway), variant A "One sheet": items and decisions share one row, like a
// spreadsheet. Left half is what the Adjuster typed, right half is what was decided.
import { cn } from "cn";
import { ChevronDown, ChevronRight, Pencil, Trash2 } from "lucide-react";
import { Fragment, type RefObject, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

import { type Item, type Line, money, SIDES } from "./model";
import {
  AskControl,
  CITED,
  ClauseRef,
  ClauseText,
  ComparisonText,
  Decision,
  FactsFields,
  FailureNotice,
  findField,
  LocationSelect,
  MissingText,
  Notice,
  NumberField,
  OutcomeMark,
  proposeLabel,
  RATES_TEXT,
  RunProgress,
  Warnings,
  WEAK_TEXT,
} from "./parts";
import { useQuotation, WithPolicyReader } from "./policy-reader";
import type { Sim } from "./use-settlement-sim";

export const NAME = "One sheet";
const CELL = "border-transparent bg-transparent shadow-none hover:border-input dark:bg-transparent";

export function VariantA({ sim }: { sim: Sim }) {
  return (
    <WithPolicyReader sim={sim}>
      {(isReading) => <Sheet sim={sim} isReading={isReading} />}
    </WithPolicyReader>
  );
}

function Sheet({ sim, isReading }: { sim: Sim; isReading: boolean }) {
  const { settlement } = sim;
  const isStale = sim.isOutdated;
  return (
    <div className="flex flex-col gap-4 pb-28">
      <Warnings warnings={sim.warnings} />
      <section className="rounded-lg border p-4">
        <h2 className="mb-3 text-sm font-semibold">Settlement Facts</h2>
        <FactsFields sim={sim} />
      </section>
      <FailureNotice sim={sim} />
      {sim.run !== null && (
        <Notice tone="plain">
          <RunProgress sim={sim} />
        </Notice>
      )}
      {sim.latest !== null && (
        <section className={cn("flex flex-col gap-2 text-sm", isStale && "opacity-60")}>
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
          {!sim.latest.isGrounded && <Notice>Reasons not checked against the Policy.</Notice>}
        </section>
      )}
      {isStale && (
        <Notice>
          <strong className="font-medium">Outdated.</strong> Items or facts changed after this was
          asked for. You can read it, but ask again before accepting.
        </Notice>
      )}
      <table className="w-full table-fixed text-left text-sm">
        <colgroup>
          <col className="w-7" />
          <col />
          <col className={cn("w-44", isReading && "xl:max-2xl:w-28")} />
          <col className={cn("w-24", isReading && "xl:max-2xl:w-20")} />
          <col className={cn("w-16", isReading && "xl:max-2xl:w-14")} />
          {settlement !== null && (
            <>
              <col className={cn("w-36", isReading && "xl:max-2xl:w-34")} />
              <col className="w-20" />
              <col className="w-24" />
              <col className="w-24" />
            </>
          )}
          <col className={settlement === null ? "w-8" : "w-20"} />
        </colgroup>
        <thead className="border-b text-muted-foreground">
          <tr>
            <th className="py-2 font-medium">#</th>
            <th className="px-3 font-medium">Damaged Item</th>
            <th className="px-3 font-medium">Location</th>
            <th className="px-3 text-right font-medium">New cost</th>
            <th className="px-3 text-right font-medium">Age</th>
            {settlement !== null && (
              <>
                <th className="border-l px-3 font-medium">Outcome</th>
                <th className="font-medium">Coverage</th>
                <th className="text-right font-medium">Depreciation</th>
                <th className="text-right font-medium">Counts</th>
              </>
            )}
            <th />
          </tr>
        </thead>
        <tbody>
          {sim.items.map((item, i) => (
            <Fragment key={item.id}>
              {sim.removed?.index === i && <RemovedRow sim={sim} />}
              <SheetRow
                item={item}
                index={i}
                sim={sim}
                line={settlement?.lines.find((l) => l.item.id === item.id)}
                agent={settlement?.agent.find((l) => l.item.id === item.id)}
              />
            </Fragment>
          ))}
          {sim.removed !== null && sim.removed.index >= sim.items.length && (
            <RemovedRow sim={sim} />
          )}
          {!sim.isLocked && <NewRow key={sim.items.length} sim={sim} />}
        </tbody>
        {settlement !== null && (
          <tfoot className={cn(isStale && "opacity-60")}>
            {settlement.totals.map((t) => (
              <TotalRows key={t.side} total={t} hasLeftOut={settlement.leftOut.length > 0} />
            ))}
          </tfoot>
        )}
      </table>
      {settlement !== null && <p className="text-xs text-muted-foreground">{RATES_TEXT}</p>}
      <ActionBar sim={sim} />
    </div>
  );
}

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
  requestAnimationFrame(() => {
    document.querySelector<HTMLElement>(`[data-row="${row}"] [data-removal]`)?.focus();
  });
}

// Stands where the item was, until the next one is removed or the agent is asked again.
function RemovedRow({ sim }: { sim: Sim }) {
  if (sim.removed === null) return null;
  const { item } = sim.removed;
  return (
    <tr data-row="removed" className="border-b bg-muted/40 text-muted-foreground">
      <td />
      <td colSpan={sim.settlement === null ? 5 : 9} className="px-3 py-2">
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

function SheetRow({
  item,
  index,
  line,
  agent,
  sim,
}: {
  item: Item;
  index: number;
  line: Line | undefined;
  agent: Line | undefined;
  sim: Sim;
}) {
  const isEdited = sim.edits[item.id] !== undefined;
  const isEditing = sim.drafts[item.id] !== undefined;
  const [shows, setShows] = useState(isEditing || (isEdited && !sim.isLocked));
  const isRemoving = sim.asksRemoval === item.id && !sim.isLocked;
  const changed = sim.changed(item.id);
  const isAtFault = sim.failure?.itemId === item.id;
  const wasCovered = agent?.outcome === "covered";
  return (
    <>
      <tr
        data-row={item.id}
        className={cn(
          "border-b align-top",
          (isAtFault || isRemoving) && "bg-destructive/10",
          isRemoving && "border-b-0",
        )}
      >
        <td className="py-2.5 text-muted-foreground tabular-nums">{index + 1}</td>
        <td>
          <textarea
            aria-label="Description"
            rows={1}
            className="block field-sizing-content w-full resize-none rounded-md border border-transparent bg-transparent px-3 py-1.5 outline-none hover:border-input focus-visible:border-ring"
            disabled={sim.isLocked}
            value={item.description}
            onChange={(e) => {
              sim.setItem(item.id, { description: e.target.value });
            }}
          />
          {(shows || item.condition !== "") && (
            <Input
              aria-label="Condition note"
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
            label="Replacement cost"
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
            label="Age in years"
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
            <td colSpan={4} className="border-l px-3 py-2 text-muted-foreground">
              New: not judged yet
            </td>
          ) : (
            <>
              <td className={cn("border-l px-3 py-2", sim.isOutdated && "opacity-60")}>
                <OutcomeMark outcome={line.outcome} />
                <div className="text-xs text-muted-foreground">
                  {isEditing && (
                    <div className="font-medium text-blue-700 dark:text-blue-400">Editing</div>
                  )}
                  <div>
                    {[
                      ...(isEdited ? [sim.isByHand ? "Decided by you" : "Edited"] : []),
                      ...(line.isByRule ? ["Set by a rule"] : []),
                      ...(changed === "changed" ? ["Item changed since"] : []),
                    ].join(" · ")}
                  </div>
                  {line.isWeak && (
                    <span className="text-amber-700 dark:text-amber-400">Check the clauses</span>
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
              <td className="py-2">{line.outcome === "covered" && SIDES[line.side]}</td>
              <td className="py-2 text-right tabular-nums">
                {line.outcome === "covered" && line.depreciation > 0 && money(-line.depreciation)}
              </td>
              <td className="py-2 text-right font-medium tabular-nums">
                {line.outcome === "covered" ? money(line.net) : "—"}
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
                  <Button
                    size="icon-xs"
                    variant="ghost"
                    className={cn(isEditing && "text-blue-700 dark:text-blue-400")}
                    aria-label={`${sim.isByHand && !isEdited ? "Decide" : "Edit"} item ${index + 1}`}
                    // An Outdated decision is asked for again, not edited; an open form can still be reached.
                    disabled={sim.isOutdated && !isEditing}
                    onClick={() => {
                      setShows(true);
                      if (isEditing) sim.askRemoval(null);
                      else sim.startEdit(line);
                      showDecision(item.id);
                    }}
                  >
                    <Pencil aria-hidden />
                  </Button>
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
                aria-label={`Why item ${index + 1}`}
                onClick={() => {
                  setShows(!shows);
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
          <td colSpan={sim.settlement === null ? 5 : 9} className="px-3 pb-2.5">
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
                {item.description}”{(isEdited || isEditing) && " and your edit"}.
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
      {shows && line !== undefined && agent !== undefined && (
        <tr className="border-b bg-muted/40">
          <td />
          <td colSpan={9} className="p-3">
            <div className="grid gap-6 lg:grid-cols-2">
              <Why line={agent} sim={sim} />
              <Decision line={line} agent={agent} sim={sim} />
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function Why({ line, sim }: { line: Line; sim: Sim }) {
  const { quoted, isCited, pick, quotation } = useQuotation();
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
      {quoted !== null && <ClauseText id={quoted} {...quotation} />}
      {line.how !== "" && (
        <div className="text-xs text-muted-foreground">
          {line.how} {line.howClause !== null && <ClauseRef id={line.howClause} />}
        </div>
      )}
    </div>
  );
}

// The next item: type, Tab across, Enter adds it and starts another.
function NewRow({ sim }: { sim: Sim }) {
  const [draft, setDraft] = useState({ description: "", cost: "", age: "" });
  const [location, setLocation] = useState<Item["location"]>(
    sim.items.at(-1)?.location ?? "living",
  );
  const ref: RefObject<HTMLInputElement | null> = useRef(null);
  const cost = Number(draft.cost.replaceAll(/[$,\s]/g, ""));
  const isReady = draft.description.trim() !== "" && cost > 0;
  const add = () => {
    if (!isReady) return;
    sim.addItem({
      description: draft.description.trim(),
      location,
      cost,
      age: draft.age.trim() === "" ? null : Number(draft.age),
      condition: "",
    });
  };
  const input = (key: keyof typeof draft, label: string, className?: string) => (
    <Input
      ref={key === "description" ? ref : undefined}
      autoFocus={key === "description" && sim.settlement === null && sim.items.length > 0}
      aria-label={`New item: ${label}`}
      placeholder={label}
      className={cn("h-8", className)}
      value={draft[key]}
      onChange={(e) => {
        setDraft({ ...draft, [key]: e.target.value });
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") add();
      }}
    />
  );
  return (
    <tr className="border-b">
      <td className="text-muted-foreground">+</td>
      <td className="py-1.5 pr-1">{input("description", "Add an item: what and how many")}</td>
      <td className="pr-1">
        <LocationSelect value={location} onChange={setLocation} />
      </td>
      <td className="pr-1">{input("cost", "$", "text-right")}</td>
      <td>{input("age", "Age", "text-right")}</td>
      <td colSpan={sim.settlement === null ? 1 : 5} className="px-2">
        {sim.settlement !== null && (
          <Button size="xs" variant="outline" disabled={!isReady} onClick={add}>
            Add
          </Button>
        )}
      </td>
    </tr>
  );
}

function TotalRows({
  total,
  hasLeftOut,
}: {
  total: NonNullable<Sim["settlement"]>["totals"][number];
  hasLeftOut: boolean;
}) {
  const row = "text-right tabular-nums";
  return (
    <>
      <tr>
        <td colSpan={5} className="pt-4 pr-3 text-right">
          <ComparisonText total={total} isIncomplete={hasLeftOut} />
        </td>
        <td colSpan={3} className="border-l px-3 pt-4 font-medium">
          {SIDES[total.side]}, {total.count} covered
        </td>
        <td className={cn(row, "pt-4")}>{money(total.cost - total.depreciation)}</td>
        <td />
      </tr>
      {total.reductions.map((r) => (
        <tr key={r.label} className="text-muted-foreground">
          <td colSpan={5} />
          <td colSpan={3} className="border-l px-3">
            {r.label} <ClauseRef id={r.clause} />
          </td>
          <td className={row}>{money(-r.amount)}</td>
          <td />
        </tr>
      ))}
      <tr>
        <td colSpan={5} />
        <td colSpan={3} className="border-l px-3 font-medium">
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

// Stays in view, like the submit bar of the Review.
function ActionBar({ sim }: { sim: Sim }) {
  const { settlement } = sim;
  return (
    <div className="fixed inset-x-0 bottom-12 z-40 border-y bg-background/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-6 py-3 text-sm">
        {settlement === null ? (
          <span>
            {sim.items.length} of at most 30 items ·{" "}
            {money(sim.items.reduce((n, i) => n + i.cost, 0))} to replace
          </span>
        ) : (
          <span>
            <strong className="text-lg font-semibold tabular-nums">
              {settlement.payable === null ? "No total yet" : money(settlement.payable)}
            </strong>{" "}
            {settlement.leftOut.length > 0 && `without ${settlement.leftOut.length} Undetermined`}
          </span>
        )}
        <span className="ml-auto text-muted-foreground">
          {sim.isLocked
            ? "Settlement Proposed. Items and facts are locked."
            : sim.blockers.join(" · ")}
        </span>
        <AskControl sim={sim} isProminent={settlement === null || sim.isOutdated} />
        {settlement !== null && !sim.isLocked && !sim.isOutdated && (
          <Button size="sm" disabled={!sim.canPropose} onClick={sim.propose}>
            {proposeLabel(sim)}
          </Button>
        )}
      </div>
    </div>
  );
}
