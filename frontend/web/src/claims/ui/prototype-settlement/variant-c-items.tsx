// PROTOTYPE (throwaway), variant C "Item by item": a list on the left, one item with its
// clauses written out in the middle, and the running calculation on the right.
import { cn } from "cn";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

import { type Item, type Line, money, SIDES } from "./model";
import {
  AskControl,
  ClauseRef,
  ClauseText,
  ComparisonText,
  Decision,
  EditButton,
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
import type { Sim } from "./use-settlement-sim";

export const NAME = "Item by item";

function urgency(line: Line | undefined): number {
  if (line === undefined || line.outcome === "undetermined") return 0;
  if (line.isWeak) return 1;
  return line.outcome === "not_covered" ? 2 : 3;
}

export function VariantC({ sim }: { sim: Sim }) {
  const lineOf = (id: string) => sim.settlement?.lines.find((l) => l.item.id === id);
  // Sorted once per recommendation, so an item doesn't jump away while it is edited.
  const [order, setOrder] = useState<{ of: unknown; ids: string[] }>({ of: null, ids: [] });
  const key = `${sim.latest?.number ?? 0}-${sim.isByHand}-${sim.items.length}`;
  if (order.of !== key) {
    const ids = sim.items.map((i) => i.id);
    if (sim.settlement !== null) ids.sort((a, b) => urgency(lineOf(a)) - urgency(lineOf(b)));
    setOrder({ of: key, ids });
  }
  const items = order.ids
    .map((id) => sim.items.find((i) => i.id === id))
    .filter((i) => i !== undefined);
  const [chosen, setChosen] = useState<string | null>(sim.failure?.itemId ?? null);
  const [isFacts, setIsFacts] = useState(false);
  const shown = items.find((i) => i.id === chosen) ?? items[0];
  const index = shown === undefined ? -1 : items.indexOf(shown);
  const go = (id: string | undefined) => {
    setIsFacts(false);
    if (id !== undefined) setChosen(id);
  };
  const add = () => {
    go(
      sim.addItem({
        description: "",
        location: shown?.location ?? "living",
        cost: 0,
        age: null,
        condition: "",
      }),
    );
  };
  const attention = items.filter((i) => sim.settlement !== null && urgency(lineOf(i.id)) < 2);
  return (
    <div className="flex flex-col gap-4 pb-20">
      <FailureNotice sim={sim} />
      <div className="grid gap-5 lg:grid-cols-[16rem_1fr_17rem]">
        <nav aria-label="Damaged Items" className="flex flex-col gap-1 text-sm">
          <button
            type="button"
            aria-pressed={isFacts}
            className={cn("rounded-md px-3 py-2 text-left font-medium", isFacts && "bg-muted")}
            onClick={() => {
              setIsFacts(true);
            }}
          >
            Settlement Facts
            {sim.settlement?.totals.some((t) => t.missing.length > 0) === true && (
              <span className="text-amber-700 dark:text-amber-400"> · blanks</span>
            )}
          </button>
          <div className="mt-2 px-3 text-xs text-muted-foreground">
            {items.length} Damaged Items
            {attention.length > 0 && `, ${attention.length} to look at first`}
          </div>
          {items.map((i) => {
            const line = lineOf(i.id);
            return (
              <button
                key={i.id}
                type="button"
                aria-pressed={!isFacts && i === shown}
                className={cn(
                  "flex items-center gap-2 rounded-md px-3 py-1.5 text-left hover:bg-muted/60",
                  !isFacts && i === shown && "bg-muted",
                  sim.failure?.itemId === i.id && "text-destructive",
                )}
                onClick={() => {
                  go(i.id);
                }}
              >
                {line !== undefined && <OutcomeMark isShort outcome={line.outcome} />}
                <span className="min-w-0 flex-1 truncate">{i.description || "New item"}</span>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {line?.isWeak === true && "⚠ "}
                  {sim.edits[i.id] !== undefined && "✎ "}
                  {line === undefined
                    ? money(i.cost)
                    : line.outcome === "covered"
                      ? money(line.net)
                      : ""}
                </span>
              </button>
            );
          })}
          {!sim.isLocked && (
            <Button size="sm" variant="outline" className="mt-2" onClick={add}>
              Add an item
            </Button>
          )}
        </nav>
        <div className="min-w-0 rounded-lg border p-5">
          {isFacts ? (
            <FactsFields sim={sim} />
          ) : shown === undefined ? (
            <p className="text-sm text-muted-foreground">
              Add the first thing the flood damaged. One item per thing or piece of repair work.
            </p>
          ) : (
            <Detail
              key={shown.id}
              item={shown}
              line={lineOf(shown.id)}
              agent={sim.settlement?.agent.find((l) => l.item.id === shown.id)}
              sim={sim}
              onFind={(fact) => {
                if (fact !== "Age") setIsFacts(true);
                setTimeout(() => {
                  findField(shown.id, fact);
                });
              }}
            />
          )}
          {!isFacts && items.length > 1 && (
            <div className="mt-6 flex items-center gap-2 border-t pt-3 text-sm">
              <Button
                size="sm"
                variant="ghost"
                disabled={index <= 0}
                onClick={() => {
                  go(items[index - 1]?.id);
                }}
              >
                <ChevronLeft aria-hidden /> Previous
              </Button>
              <span className="mx-auto text-muted-foreground">
                {index + 1} of {items.length}
              </span>
              <Button
                size="sm"
                variant="ghost"
                disabled={index >= items.length - 1}
                onClick={() => {
                  go(items[index + 1]?.id);
                }}
              >
                Next <ChevronRight aria-hidden />
              </Button>
            </div>
          )}
        </div>
        <Ledger sim={sim} />
      </div>
    </div>
  );
}

function Detail({
  item,
  line,
  agent,
  sim,
  onFind,
}: {
  item: Item;
  line: Line | undefined;
  agent: Line | undefined;
  sim: Sim;
  onFind: (fact: string) => void;
}) {
  const edit = sim.edits[item.id];
  return (
    <div className="flex flex-col gap-4 text-sm">
      <div className="flex flex-col gap-3">
        <Input
          aria-label="Description"
          placeholder="What, how many, and how it's installed"
          className="h-10 font-semibold md:text-base"
          disabled={sim.isLocked}
          value={item.description}
          onChange={(e) => {
            sim.setItem(item.id, { description: e.target.value });
          }}
        />
        <div className="flex flex-wrap gap-3">
          <label className="flex flex-col gap-1">
            Location
            <LocationSelect
              disabled={sim.isLocked}
              value={item.location}
              onChange={(location) => {
                sim.setItem(item.id, { location });
              }}
            />
          </label>
          <label className="flex flex-col gap-1">
            Replacement cost
            <NumberField
              kind="cost"
              label="Replacement cost"
              prefix="$"
              className="w-28"
              disabled={sim.isLocked}
              value={item.cost === 0 ? null : item.cost}
              onChange={(cost) => {
                sim.setItem(item.id, { cost: cost ?? 0 });
              }}
            />
          </label>
          <label className="flex flex-col gap-1">
            Age
            <NumberField
              kind="age"
              label="Age in years"
              field={`age-${item.id}`}
              className="w-16"
              disabled={sim.isLocked}
              value={item.age}
              onChange={(age) => {
                sim.setItem(item.id, { age });
              }}
            />
          </label>
          <label className="flex min-w-40 flex-1 flex-col gap-1">
            Condition
            <Input
              className="h-8"
              placeholder="Optional"
              disabled={sim.isLocked}
              value={item.condition}
              onChange={(e) => {
                sim.setItem(item.id, { condition: e.target.value });
              }}
            />
          </label>
        </div>
      </div>
      {sim.changed(item.id) !== null && (
        <Notice>
          {line === undefined
            ? "New: the recommendation doesn't know this item."
            : "Changed since the recommendation, which still shows the earlier facts."}
        </Notice>
      )}
      {line !== undefined && agent !== undefined && (
        <section className="flex flex-col gap-3 border-t pt-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-base">
              <OutcomeMark outcome={line.outcome} />
            </span>
            {line.outcome === "covered" && (
              <span>
                {SIDES[line.side]} · <strong className="font-semibold">{money(line.net)}</strong>
                {line.depreciation > 0 &&
                  ` (${money(line.item.cost)} less ${money(line.depreciation)})`}
              </span>
            )}
            <span className="ml-auto">
              {edit === undefined && (
                <EditButton line={line} sim={sim}>
                  {sim.isByHand ? "Decide" : "Edit"}
                </EditButton>
              )}
            </span>
          </div>
          <MissingText line={line} onFind={onFind} />
          {(edit !== undefined || sim.drafts[item.id] !== undefined) && (
            <div className="rounded-md bg-muted/50 p-3">
              <Decision line={line} agent={agent} sim={sim} />
            </div>
          )}
          {!sim.isByHand && (
            <>
              <div>
                {edit !== undefined && <div className="font-medium">The agent's reason</div>}
                {agent.isByRule && (
                  <div className="text-xs text-muted-foreground">Set by a rule, not the agent</div>
                )}
                <p>{agent.reason}</p>
              </div>
              {line.isWeak && <Notice>{WEAK_TEXT}</Notice>}
              {agent.clauses.map((id) => (
                <div key={id}>
                  <code className="text-xs">{id}</code>
                  <ClauseText id={id} />
                </div>
              ))}
              {line.how !== "" && (
                <div className="text-xs text-muted-foreground">
                  {line.how} {line.howClause !== null && <ClauseRef id={line.howClause} />}
                  {line.depreciation > 0 && edit === undefined && ` ${RATES_TEXT}`}
                </div>
              )}
            </>
          )}
        </section>
      )}
    </div>
  );
}

function Ledger({ sim }: { sim: Sim }) {
  const { settlement } = sim;
  return (
    <aside className="flex flex-col gap-4 self-start text-sm lg:sticky lg:top-4">
      {sim.run !== null && <RunProgress sim={sim} />}
      {settlement !== null && (
        <div
          className={cn(
            "flex flex-col gap-3 rounded-lg border p-4",
            sim.isOutdated && "opacity-60",
          )}
        >
          <div>
            <div className="text-xs text-muted-foreground">
              {sim.isLocked
                ? "Proposed Settlement"
                : sim.isByHand
                  ? "Decided by hand"
                  : `Recommendation ${sim.latest?.number ?? ""}`}
            </div>
            <div className="text-2xl font-semibold tabular-nums">
              {settlement.payable === null ? "No total yet" : money(settlement.payable)}
            </div>
            {sim.editCount > 0 && !sim.isByHand && sim.original?.payable != null && (
              <div className="text-xs text-muted-foreground">
                Agent: {money(sim.original.payable)}
              </div>
            )}
          </div>
          {settlement.totals.map((t) => (
            <dl key={t.side} className="grid grid-cols-[1fr_auto] gap-x-3 border-t pt-2">
              <dt className="font-medium">{SIDES[t.side]}</dt>
              <dd className="text-right tabular-nums">{money(t.cost)}</dd>
              {t.depreciation > 0 && (
                <>
                  <dt className="text-muted-foreground">Depreciation</dt>
                  <dd className="text-right tabular-nums">{money(-t.depreciation)}</dd>
                </>
              )}
              {t.reductions.map((r) => (
                <div key={r.label} className="col-span-2 grid grid-cols-subgrid">
                  <dt className="text-muted-foreground">
                    {r.label} <ClauseRef id={r.clause} />
                  </dt>
                  <dd className="text-right tabular-nums">{money(-r.amount)}</dd>
                </div>
              ))}
              <dt className="font-medium">Payable</dt>
              <dd className="border-t text-right font-semibold tabular-nums">
                {t.payable === null ? "?" : money(t.payable)}
              </dd>
              <dd className="col-span-2">
                {t.missing.length > 0 ? (
                  <span className="text-amber-700 dark:text-amber-400">
                    Needs: {t.missing.join(", ")}
                  </span>
                ) : (
                  <ComparisonText total={t} isIncomplete={settlement.leftOut.length > 0} />
                )}
              </dd>
            </dl>
          ))}
          {!sim.isByHand && sim.editCount === 0 && (
            <p className="border-t pt-2 text-xs">
              {sim.summary ?? "The agent gave no summary this time."}
            </p>
          )}
        </div>
      )}
      {sim.latest?.isGrounded === false && <Notice>Reasons not checked against the Policy.</Notice>}
      {sim.isOutdated && (
        <Notice>
          <strong className="font-medium">Outdated.</strong> Ask again before accepting.
        </Notice>
      )}
      {sim.isLocked ? (
        <p>Settlement Proposed. Items and facts are locked.</p>
      ) : (
        <div className="flex flex-col gap-2">
          {settlement !== null && !sim.isOutdated && (
            <Button size="sm" disabled={!sim.canPropose} onClick={sim.propose}>
              {proposeLabel(sim)}
            </Button>
          )}
          <AskControl sim={sim} isProminent={settlement === null || sim.isOutdated} />
          <ul className="text-xs text-muted-foreground">
            {sim.blockers.map((b) => (
              <li key={b}>{b}</li>
            ))}
          </ul>
        </div>
      )}
      <Warnings warnings={sim.warnings} />
    </aside>
  );
}
