// PROTOTYPE (throwaway), variant B "Report + Policy": two tabs. Items are a list you fill in;
// the recommendation is a document to read, with the Policy itself open beside it.
import { cn } from "cn";
import { Pencil, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Dialog } from "@/shared/ui/dialog";
import { Input } from "@/shared/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";

import { type Item, type Line, LOCATIONS, money, OUTCOMES, SIDES } from "./model";
import {
  AskControl,
  ComparisonText,
  EditButton,
  EditFields,
  FactsFields,
  FailureNotice,
  itemFacts,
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
import { passage, POLICY_EDITION, sectionOf } from "./policy";
import type { Sim } from "./use-settlement-sim";

export const NAME = "Report + Policy";

export function VariantB({ sim }: { sim: Sim }) {
  const hasReport = sim.settlement !== null || sim.run !== null || sim.failure !== null;
  const [tab, setTab] = useState(hasReport ? "report" : "items");
  const [seen, setSeen] = useState(hasReport);
  // Asking moves on to the report, where the wait is shown.
  if (hasReport !== seen) {
    setSeen(hasReport);
    if (hasReport) setTab("report");
  }
  return (
    <Tabs value={tab} onValueChange={setTab} className="gap-4 pb-20">
      <TabsList>
        <TabsTrigger value="items" className="px-4">
          1 · Damaged Items ({sim.items.length})
        </TabsTrigger>
        <TabsTrigger value="report" className="px-4" disabled={!hasReport}>
          2 · {sim.isLocked ? "Proposed Settlement" : "Recommendation"}
          {sim.isOutdated && " (Outdated)"}
        </TabsTrigger>
      </TabsList>
      <TabsContent value="items">
        <ItemsStep sim={sim} />
      </TabsContent>
      <TabsContent value="report">
        <Report
          sim={sim}
          onItems={() => {
            setTab("items");
          }}
        />
      </TabsContent>
    </Tabs>
  );
}

const BLANK = { description: "", location: "living", cost: 0, age: null, condition: "" } as const;

function ItemsStep({ sim }: { sim: Sim }) {
  const [editing, setEditing] = useState<Item | "new" | null>(null);
  const places = Object.entries(LOCATIONS).filter(([key]) =>
    sim.items.some((i) => i.location === key),
  );
  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_18rem]">
      <div className="flex flex-col gap-5">
        {!sim.isLocked && (
          <Button
            variant="outline"
            className="self-start"
            onClick={() => {
              setEditing("new");
            }}
          >
            Add an item
          </Button>
        )}
        {sim.items.length === 0 && (
          <p className="text-sm text-muted-foreground">
            List what the flood damaged, one row per thing or piece of repair work.
          </p>
        )}
        {places.map(([key, name]) => (
          <section key={key}>
            <h3 className="mb-1 text-sm font-semibold">{name}</h3>
            <ul className="divide-y rounded-lg border text-sm">
              {sim.items
                .filter((i) => i.location === key)
                .map((i) => (
                  <li key={i.id} className="flex items-center gap-3 px-3 py-2">
                    <div className="min-w-0 flex-1">
                      {i.description}
                      <div className="text-xs text-muted-foreground">
                        {i.age === null ? "Age not given" : `${i.age} years old`}
                        {i.condition !== "" && ` · ${i.condition}`}
                        {sim.changed(i.id) !== null && " · changed since the recommendation"}
                      </div>
                    </div>
                    <span className="tabular-nums">{money(i.cost)}</span>
                    {!sim.isLocked && (
                      <>
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          aria-label={`Change ${i.description}`}
                          onClick={() => {
                            setEditing(i);
                          }}
                        >
                          <Pencil aria-hidden />
                        </Button>
                        <Button
                          size="icon-xs"
                          variant="ghost"
                          aria-label={`Remove ${i.description}`}
                          onClick={() => {
                            sim.removeItem(i.id);
                          }}
                        >
                          <Trash2 aria-hidden />
                        </Button>
                      </>
                    )}
                  </li>
                ))}
            </ul>
          </section>
        ))}
      </div>
      <aside className="flex flex-col gap-4">
        <h3 className="text-sm font-semibold">Settlement Facts</h3>
        <FactsFields sim={sim} className="flex-col flex-nowrap items-start" />
        <hr />
        <p className="text-sm">
          {sim.items.length} items, {money(sim.items.reduce((n, i) => n + i.cost, 0))} to replace
        </p>
        <AskControl sim={sim} />
      </aside>
      {editing !== null && (
        <ItemDialog
          item={editing === "new" ? null : editing}
          sim={sim}
          onClose={() => {
            setEditing(null);
          }}
        />
      )}
    </div>
  );
}

function ItemDialog({ item, sim, onClose }: { item: Item | null; sim: Sim; onClose: () => void }) {
  const [draft, setDraft] = useState<Omit<Item, "id">>(item ?? BLANK);
  const isReady = draft.description.trim() !== "" && draft.cost > 0;
  const save = () => {
    if (item === null) sim.addItem(draft);
    else sim.setItem(item.id, draft);
  };
  return (
    <Dialog title={item === null ? "Add an item" : "Change the item"} onClose={onClose}>
      <form
        className="flex flex-col gap-3 text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          if (!isReady) return;
          save();
          onClose();
        }}
      >
        <label className="flex flex-col gap-1">
          What, how many, and how it's installed
          <Input
            autoFocus
            value={draft.description}
            onChange={(e) => {
              setDraft({ ...draft, description: e.target.value });
            }}
          />
        </label>
        <label className="flex flex-col gap-1">
          Location
          <LocationSelect
            value={draft.location}
            onChange={(location) => {
              setDraft({ ...draft, location });
            }}
          />
        </label>
        <div className="flex gap-3">
          <label className="flex flex-1 flex-col gap-1">
            Replacement cost, all together
            <NumberField
              label="Replacement cost"
              prefix="$"
              value={draft.cost === 0 ? null : draft.cost}
              onChange={(cost) => {
                setDraft({ ...draft, cost: cost ?? 0 });
              }}
            />
          </label>
          <label className="flex flex-1 flex-col gap-1">
            Age in years (optional)
            <NumberField
              label="Age"
              value={draft.age}
              onChange={(age) => {
                setDraft({ ...draft, age });
              }}
            />
          </label>
        </div>
        <label className="flex flex-col gap-1">
          Condition (optional)
          <Input
            value={draft.condition}
            onChange={(e) => {
              setDraft({ ...draft, condition: e.target.value });
            }}
          />
        </label>
        <div className="mt-2 flex gap-2">
          <Button type="submit" disabled={!isReady}>
            Save
          </Button>
          {item === null && (
            <Button
              variant="outline"
              type="button"
              disabled={!isReady}
              onClick={() => {
                save();
                setDraft({ ...BLANK, location: draft.location });
              }}
            >
              Save and add another
            </Button>
          )}
        </div>
      </form>
    </Dialog>
  );
}

function Report({ sim, onItems }: { sim: Sim; onItems: () => void }) {
  const { settlement } = sim;
  const [cited, setCited] = useState("III.A.8");
  const [editing, setEditing] = useState<string | null>(null);
  if (settlement === null) {
    return (
      <div className="flex max-w-3xl flex-col gap-4">
        <Warnings warnings={sim.warnings} />
        <FailureNotice sim={sim} />
        <RunProgress sim={sim} />
      </div>
    );
  }
  const of = (outcome: Line["outcome"], side?: string) =>
    settlement.lines.filter(
      (l) => l.outcome === outcome && (side === undefined || l.side === side),
    );
  const entry = (line: Line) => (
    <Entry
      key={line.item.id}
      line={line}
      agent={settlement.agent.find((l) => l.item.id === line.item.id) ?? line}
      sim={sim}
      cited={cited}
      onCite={setCited}
      onEdit={() => {
        setEditing(line.item.id);
      }}
      onItems={onItems}
    />
  );
  const edited = settlement.lines.find((l) => l.item.id === editing);
  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_23rem]">
      <article className="flex flex-col gap-5 text-sm">
        <Warnings warnings={sim.warnings} />
        {sim.run !== null && <RunProgress sim={sim} />}
        {sim.isOutdated && (
          <Notice>
            <strong className="font-medium">Outdated.</strong> Items or facts changed after this was
            asked for. Ask again before accepting.
          </Notice>
        )}
        <header className={cn("flex flex-col gap-2", sim.isOutdated && "opacity-60")}>
          <div className="text-muted-foreground">
            {sim.isLocked
              ? "Proposed Settlement"
              : sim.isByHand
                ? "Settlement decided by hand"
                : `Settlement Recommendation ${sim.latest?.number ?? ""}`}
            {sim.editCount > 0 && !sim.isByHand && ` · ${sim.editCount} edited by you`}
          </div>
          <div className="text-4xl font-semibold tabular-nums">
            {settlement.payable === null ? "No total yet" : money(settlement.payable)}
          </div>
          {sim.editCount > 0 && !sim.isByHand && sim.original?.payable != null && (
            <div className="text-muted-foreground">
              The agent proposed {money(sim.original.payable)}
            </div>
          )}
          {!sim.isByHand && sim.editCount === 0 && (
            <p className="text-base">{sim.summary ?? "The agent gave no summary this time."}</p>
          )}
          {sim.latest?.isGrounded === false && (
            <Notice>Reasons not checked against the Policy.</Notice>
          )}
        </header>
        {of("undetermined").length > 0 && (
          <section className="rounded-lg border border-amber-500/50 p-4">
            <h3 className="font-semibold">
              Undetermined: {of("undetermined").length} left out of the total
            </h3>
            {of("undetermined").map(entry)}
          </section>
        )}
        {settlement.totals.map((t) => (
          <section key={t.side} className={cn(sim.isOutdated && "opacity-60")}>
            <h3 className="flex border-b pb-1 text-base font-semibold">
              {SIDES[t.side]}
              <span className="ml-auto tabular-nums">
                {t.payable === null ? "?" : money(t.payable)}
              </span>
            </h3>
            {of("covered", t.side).map(entry)}
            {t.reductions.map((r) => (
              <div key={r.label} className="flex py-1 text-muted-foreground">
                {r.label}
                <Cite id={r.clause} cited={cited} onCite={setCited} />
                <span className="ml-auto tabular-nums">{money(-r.amount)}</span>
              </div>
            ))}
            {t.missing.length > 0 && <Notice>Needs: {t.missing.join(", ")}</Notice>}
            <ComparisonText total={t} isIncomplete={settlement.leftOut.length > 0} />
          </section>
        ))}
        {of("not_covered").length > 0 && (
          <section className={cn(sim.isOutdated && "opacity-60")}>
            <h3 className="border-b pb-1 text-base font-semibold">Not Covered</h3>
            {of("not_covered").map(entry)}
          </section>
        )}
        <p className="text-xs text-muted-foreground">{RATES_TEXT}</p>
        <footer className="flex flex-wrap items-center gap-3 border-t pt-4">
          {sim.isLocked ? (
            <span>Settlement Proposed. Items and facts are locked.</span>
          ) : (
            <>
              <Button disabled={!sim.canPropose} onClick={sim.propose}>
                {proposeLabel(sim)}
              </Button>
              <AskControl sim={sim} isProminent={sim.isOutdated} />
              <span className="text-muted-foreground">{sim.blockers.join(" · ")}</span>
            </>
          )}
        </footer>
      </article>
      <PolicyReader cited={cited} />
      {edited !== undefined && sim.edits[edited.item.id] !== undefined && (
        <Dialog
          title={sim.isByHand ? "Decide" : "Edit the decision"}
          onClose={() => {
            setEditing(null);
          }}
        >
          <p className="mb-3 text-sm">{edited.item.description}</p>
          <EditFields
            line={edited}
            agent={settlement.agent.find((l) => l.item.id === editing) ?? edited}
            sim={sim}
          />
        </Dialog>
      )}
    </div>
  );
}

function Cite({ id, cited, onCite }: { id: string; cited: string; onCite: (id: string) => void }) {
  return (
    <button
      type="button"
      aria-pressed={cited === id}
      className={cn(
        "ml-1.5 rounded px-1 font-mono text-xs underline decoration-dotted underline-offset-4",
        cited === id && "bg-yellow-200 dark:bg-yellow-800",
      )}
      onClick={() => {
        onCite(id);
      }}
    >
      {id}
    </button>
  );
}

function Entry({
  line,
  agent,
  sim,
  cited,
  onCite,
  onEdit,
  onItems,
}: {
  line: Line;
  agent: Line;
  sim: Sim;
  cited: string;
  onCite: (id: string) => void;
  onEdit: () => void;
  onItems: () => void;
}) {
  const edit = sim.edits[line.item.id];
  return (
    <div className="flex gap-3 border-b border-dashed py-2.5 last:border-0">
      <div className="min-w-0 flex-1">
        <div className="font-medium">{line.item.description}</div>
        <div className="text-xs text-muted-foreground">{itemFacts(line.item)}</div>
        {edit === undefined ? (
          <p className="mt-1">
            {line.reason}
            {line.clauses.map((id) => (
              <Cite key={id} id={id} cited={cited} onCite={onCite} />
            ))}
          </p>
        ) : (
          <p className="mt-1">
            <strong className="font-medium">You:</strong> {edit.reason || "no reason given yet"}
            {!sim.isByHand && (
              <span className="block text-muted-foreground">
                The agent: {OUTCOMES[agent.outcome]}
                {agent.outcome === "covered" && `, ${money(agent.net)}`}. {agent.reason}
                {agent.clauses.map((id) => (
                  <Cite key={id} id={id} cited={cited} onCite={onCite} />
                ))}
              </span>
            )}
          </p>
        )}
        <MissingText line={line} onFind={onItems} />
        {line.isByRule && (
          <p className="text-xs text-muted-foreground">Set by a rule, not the agent.</p>
        )}
        {line.isWeak && <p className="text-amber-700 dark:text-amber-400">{WEAK_TEXT}</p>}
        {line.outcome === "covered" && line.depreciation > 0 && (
          <p className="text-xs text-muted-foreground">
            {money(line.item.cost)} less {money(line.depreciation)}. {line.how}
            {line.howClause !== null && <Cite id={line.howClause} cited={cited} onCite={onCite} />}
          </p>
        )}
      </div>
      <div className="flex flex-col items-end gap-1">
        <span className="font-medium tabular-nums">
          {line.outcome === "covered" ? money(line.net) : <OutcomeMark outcome={line.outcome} />}
        </span>
        {!sim.isLocked && !sim.isOutdated && (
          <span
            // The first click makes the edit; this only opens the dialog on it.
            onClickCapture={onEdit}
          >
            {edit === undefined ? (
              <EditButton line={line} sim={sim}>
                {sim.isByHand ? "Decide" : "Edit"}
              </EditButton>
            ) : (
              <Button size="xs" variant="outline">
                Change
              </Button>
            )}
          </span>
        )}
      </div>
    </div>
  );
}

// The Policy, opened at the cited clause, with what stands around it.
function PolicyReader({ cited }: { cited: string }) {
  const section = sectionOf(cited);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = ref.current;
    const target = box?.querySelector<HTMLElement>("[data-cited]");
    if (box && target) box.scrollTop = target.offsetTop - box.offsetTop - 60;
  }, [cited]);
  const isUnder = (id: string | null, under?: string) => {
    const own = id ?? under ?? "";
    return own === cited || own.startsWith(`${cited}.`);
  };
  return (
    <aside className="sticky top-4 flex h-[calc(100svh-6rem)] flex-col self-start rounded-lg border max-lg:hidden">
      <div className="border-b px-3 py-2 text-sm">
        <strong className="font-medium">The Policy</strong>{" "}
        <span className="text-xs text-muted-foreground">{POLICY_EDITION}</span>
      </div>
      <div ref={ref} className="flex-1 overflow-y-auto p-3 text-sm leading-relaxed">
        {passage(section).map((c, i) => (
          <p
            key={c.id ?? `text-${i}`}
            data-cited={c.id === cited ? "" : undefined}
            style={{ paddingLeft: `${Math.max(0, c.level - 1) * 0.9}rem` }}
            className={cn(
              "py-0.5",
              c.level < 2 && "font-semibold",
              isUnder(c.id, c.under) && "bg-yellow-200/70 dark:bg-yellow-800/60",
            )}
          >
            {c.label} {c.text}
          </p>
        ))}
      </div>
    </aside>
  );
}
