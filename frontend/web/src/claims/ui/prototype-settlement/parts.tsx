// PROTOTYPE (throwaway): small pieces all three variants use. Layout stays theirs.
import { cn } from "cn";
import {
  BookOpen,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  CircleX,
  Plus,
  TriangleAlert,
  X,
} from "lucide-react";
import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { NativeSelect, NativeSelectOption } from "@/shared/ui/native-select";

import {
  BUILDING_TYPES,
  type CoverageTotal,
  type Edit,
  editProblem,
  type Facts,
  type Item,
  type Line,
  type Location,
  LOCATIONS,
  money,
  needsFullCost,
  type NumberKind,
  OCCUPANCIES,
  type Outcome,
  OUTCOMES,
  readNumber,
  SIDES,
} from "./model";
import type { FieldKey } from "../../hooks/use-claim";
import { clause, findClauses, passage, trail } from "./policy";
import { Marked, useQuotation } from "./policy-reader";
import { clock, firstEdit, type Sim, type Warning } from "./use-settlement-sim";

const LOOK = {
  covered: [CircleCheck, "text-emerald-700 dark:text-emerald-400"],
  not_covered: [CircleX, "text-muted-foreground"],
  undetermined: [CircleHelp, "text-amber-700 dark:text-amber-400"],
} as const;

export function OutcomeMark({
  outcome,
  isShort = false,
  isMuted = false,
}: {
  outcome: Outcome;
  isShort?: boolean;
  isMuted?: boolean;
}) {
  const [Icon, color] = LOOK[outcome];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 font-medium whitespace-nowrap",
        isMuted ? "text-muted-foreground" : color,
      )}
    >
      <Icon aria-hidden className="size-4 shrink-0" />
      <span className={cn(isShort && "sr-only")}>{OUTCOMES[outcome]}</span>
    </span>
  );
}

export function Notice({
  children,
  tone = "warning",
}: {
  children: ReactNode;
  tone?: "warning" | "error" | "plain";
}) {
  const Icon = tone === "error" ? CircleAlert : TriangleAlert;
  return (
    <div
      className={cn(
        "flex gap-2 rounded-md border px-3 py-2 text-sm",
        tone === "warning" && "border-amber-500/40 bg-amber-500/10",
        tone === "error" && "border-destructive/40 bg-destructive/10",
      )}
    >
      {tone !== "plain" && <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

export function Warnings({ warnings }: { warnings: Warning[] }) {
  if (warnings.length === 0) return null;
  return (
    <Notice>
      <ul
        aria-label="Warnings"
        data-field="warnings"
        tabIndex={-1}
        className="flex flex-col gap-1 outline-none"
      >
        {warnings.map((w) => (
          <li key={w.title}>
            <strong className="font-medium">{w.title}.</strong> {w.text}{" "}
            {w.clause !== undefined && <ClauseRef id={w.clause} />}
          </li>
        ))}
      </ul>
    </Notice>
  );
}

export const CITED = "bg-yellow-200 dark:bg-yellow-800";

// A clause mentioned in a line of text. Its words open right below the line.
export function ClauseRef({ id }: { id: string }) {
  const { quoted, isCited, pick, quotation } = useQuotation();
  return (
    <>
      <button
        type="button"
        aria-expanded={quoted !== null}
        title="Read the clause"
        className={cn(
          "font-mono text-xs underline decoration-dotted underline-offset-4 hover:decoration-solid",
          isCited(id) && CITED,
        )}
        onClick={(e) => {
          pick(id, e.currentTarget);
        }}
      >
        {id}
      </button>
      {quoted !== null && (
        <div className="my-2 font-normal text-foreground">
          <ClauseText id={id} {...quotation} />
        </div>
      )}
    </>
  );
}

// The Policy's own words, with the headings they stand under. A clause that only opens a
// list ("provided:") says nothing without it, so the list comes along.
export function ClauseText({
  id,
  quote,
  others = [],
  onShow,
  ...rest
}: {
  id: string;
  quote?: string | undefined;
  // Cited for the same item: they stand out from the rest of a long list.
  others?: string[];
  onShow?: (() => void) | undefined;
  "data-quotation"?: string;
}) {
  const own = clause(id);
  const isOpening = own !== undefined && (/[:—]$/u.test(own.text) || own.text.length < 40);
  const parts = isOpening ? passage(id) : [own].filter((c) => c !== undefined);
  return (
    <div {...rest} className="flex flex-col items-start gap-2">
      <blockquote
        // Focusable where it scrolls, so that the keyboard can read on.
        tabIndex={isOpening ? 0 : undefined}
        className="max-h-72 overflow-y-auto border-l-2 pl-3 text-sm"
      >
        <div className="text-xs text-muted-foreground">
          {trail(id)
            .map((c) => `${c.label} ${c.text.length > 90 ? `${c.text.slice(0, 90)}…` : c.text}`)
            .join(" › ")}
        </div>
        {parts.map((c, i) => (
          <p
            key={c.id ?? i}
            className={cn(c.id !== null && c.id !== id && others.includes(c.id) && CITED)}
          >
            {c.label !== "" && <span className="font-medium">{c.label} </span>}
            <Marked text={c.text} quote={c.id === id ? quote : undefined} />
          </p>
        ))}
      </blockquote>
      {onShow !== undefined && (
        <Button type="button" size="xs" variant="outline" onClick={onShow}>
          <BookOpen aria-hidden /> Show in the Policy
        </Button>
      )}
    </div>
  );
}

export const WEAK_TEXT =
  "The cited clauses may not support this reason. Read them before accepting.";
export const RATES_TEXT = "The useful lives behind depreciation are our assumption, not FEMA's.";

export function MissingText({ line, onFind }: { line: Line; onFind?: (fact: string) => void }) {
  if (line.outcome !== "undetermined") return null;
  return (
    <span className="text-amber-700 dark:text-amber-400">
      {line.question !== null && `Open question: ${line.question}`}
      {line.missing.length > 0 && (
        <>
          Missing:{" "}
          {line.missing.map((fact, i) => (
            <span key={fact}>
              {i > 0 && ", "}
              {onFind === undefined ? (
                fact
              ) : (
                <button
                  type="button"
                  className="text-left underline underline-offset-4"
                  onClick={() => {
                    onFind(fact);
                  }}
                >
                  {fact}
                </button>
              )}
            </span>
          ))}
        </>
      )}
      {line.question === null && line.missing.length === 0 && "Not decided yet"}
    </span>
  );
}

// Moves to the field a missing fact belongs in.
export function findField(itemId: string, fact: string) {
  const key =
    { Age: `age-${itemId}`, "Full replacement cost": "fact-fullCost", Occupancy: "fact-occupancy" }[
      fact
    ] ??
    {
      "Building type": "fact-buildingType",
      "Building coverage limit": "fact-limitA",
      "Contents coverage limit": "fact-limitB",
      "Building deductible": "fact-deductibleA",
      "Contents deductible": "fact-deductibleB",
    }[fact];
  focusField(key ?? "");
}

export function focusField(key: string) {
  const field = document.querySelector<HTMLElement>(`[data-field="${key}"]`);
  field?.scrollIntoView({ block: "center" });
  field?.focus({ preventScroll: true });
}

// What is wrong with a field, right below it, over whatever is there.
export function ProblemText({ id, children }: { id?: string; children: string }) {
  return (
    <span
      id={id}
      role="alert"
      className="absolute top-full right-0 z-20 mt-1 w-max max-w-52 rounded-md border border-destructive/50 bg-background px-2 py-1 text-left text-xs text-destructive shadow-md"
    >
      {children}
    </span>
  );
}

// A number that may be half typed; blank is null. What can't be read stays in the field,
// marked, and never becomes the value.
export function NumberField({
  value,
  onChange,
  onProblem,
  onEnter,
  kind = "money",
  field,
  label,
  prefix = "",
  className,
  disabled,
}: {
  value: number | null;
  onChange: (value: number | null) => void;
  onProblem?: (problem: string | null) => void;
  // Enter keeps the value; this says where to go from there.
  onEnter?: (from: HTMLElement) => void;
  kind?: NumberKind;
  field?: string;
  label: string;
  prefix?: string;
  className?: string;
  disabled?: boolean;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const problemId = useId();
  const shown = value === null ? "" : prefix + value.toLocaleString("en-US");
  const commit = (): boolean => {
    if (draft === null) return true;
    const read = readNumber(draft, kind);
    if (read.problem !== problem) {
      setProblem(read.problem);
      onProblem?.(read.problem);
    }
    if (read.problem !== null) return false;
    if (read.value !== value) onChange(read.value);
    setDraft(null);
    return true;
  };
  return (
    <span className="relative block">
      <Input
        aria-label={label}
        aria-invalid={problem !== null}
        aria-describedby={problem === null ? undefined : problemId}
        data-field={field}
        inputMode="decimal"
        disabled={disabled}
        className={cn("h-8 text-right tabular-nums", className)}
        value={draft ?? shown}
        onChange={(e) => {
          setDraft(e.target.value);
        }}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key !== "Enter") return;
          e.preventDefault();
          const input = e.currentTarget;
          if (commit()) onEnter?.(input);
          // The bar grows by a line for the problem, and mustn't cover the field it is about.
          else
            requestAnimationFrame(() => {
              input.parentElement?.scrollIntoView({ block: "nearest" });
            });
        }}
      />
      {problem !== null && <ProblemText id={problemId}>{problem}</ProblemText>}
    </span>
  );
}

export function LocationSelect({
  value,
  onChange,
  className,
  disabled,
}: {
  value: Location;
  onChange: (value: Location) => void;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <NativeSelect
      size="sm"
      aria-label="Location"
      disabled={disabled}
      className={className}
      value={value}
      onChange={(e) => {
        onChange(e.target.value as Location);
      }}
    >
      {Object.entries(LOCATIONS).map(([key, name]) => (
        <NativeSelectOption key={key} value={key}>
          {name}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}

// Only what the Review doesn't hold can be typed; `isAll` also shows what it does hold.
const REVIEW_FACTS = [
  ["buildingType", "Building type"],
  ["occupancy", "Occupancy"],
  ["limitA", "Building coverage limit"],
  ["deductibleA", "Building deductible"],
  ["limitB", "Contents coverage limit"],
  ["deductibleB", "Contents deductible"],
] as const;

const FIELD_OF = {
  buildingType: "building_type",
  occupancy: "occupancy",
  limitA: "coverage_a.amount_of_coverage",
  deductibleA: "coverage_a.deductible",
  limitB: "coverage_b.amount_of_coverage",
  deductibleB: "coverage_b.deductible",
} as const;

// Opens the reviewed field that a fact comes from.
export const ShowFieldContext = createContext<(field: FieldKey) => void>(() => undefined);

export function FactsFields({ sim, className }: { sim: Sim; className?: string }) {
  const { facts, setFacts, isLocked } = sim;
  const showField = useContext(ShowFieldContext);
  // The Review's blanks stay fields once filled in here.
  const [blanks] = useState(() => REVIEW_FACTS.filter(([key]) => facts[key] === null));
  const known = REVIEW_FACTS.filter((f) => !blanks.includes(f));
  const text = (key: keyof Facts) => {
    const v = facts[key];
    if (typeof v === "number") return money(v);
    return { ...BUILDING_TYPES, ...OCCUPANCIES }[String(v) as keyof typeof BUILDING_TYPES] ?? "";
  };
  // How many items wait for a fact: its field says so, not only their rows.
  const waiting = (fact: string) =>
    sim.settlement?.lines.filter((l) => l.outcome === "undetermined" && l.missing.includes(fact))
      .length ?? 0;
  const forCost = waiting("Full replacement cost");
  const problemOf = (key: string) => (problem: string | null) => {
    sim.setProblem(key, problem);
  };
  return (
    <div className={cn("flex flex-wrap items-end gap-x-6 gap-y-3 text-sm", className)}>
      <label className="flex flex-col gap-1">
        <span>
          Full replacement cost of the house{" "}
          {forCost > 0 ? (
            <span className="text-amber-700 dark:text-amber-400">
              (needed for {forCost} {forCost === 1 ? "item" : "items"})
            </span>
          ) : (
            facts.fullCost === null &&
            !needsFullCost(facts) && (
              <span className="text-muted-foreground">(not needed at the maximum coverage)</span>
            )
          )}
        </span>
        <NumberField
          label="Full replacement cost of the house"
          field="fact-fullCost"
          prefix="$"
          className={cn("w-40", forCost > 0 && "border-amber-500")}
          disabled={isLocked}
          onProblem={problemOf("fact-fullCost")}
          value={facts.fullCost}
          onChange={(fullCost) => {
            setFacts({ fullCost });
          }}
        />
      </label>
      <label className="flex flex-col gap-1">
        <span>Elevated, with below-floor limits</span>
        <NativeSelect
          size="sm"
          data-field="fact-elevated"
          disabled={isLocked}
          value={facts.elevated}
          onChange={(e) => {
            setFacts({ elevated: e.target.value as Facts["elevated"] });
          }}
        >
          <NativeSelectOption value="yes">Yes</NativeSelectOption>
          <NativeSelectOption value="no">No</NativeSelectOption>
          <NativeSelectOption value="unknown">Unknown</NativeSelectOption>
        </NativeSelect>
      </label>
      {blanks.map(([key, name]) => (
        <label key={key} className="flex flex-col gap-1">
          <span>
            {name} <span className="text-amber-700 dark:text-amber-400">(blank in the Review)</span>
          </span>
          <NumberField
            label={name}
            field={`fact-${key}`}
            prefix="$"
            className={cn("w-40", facts[key] === null && "border-amber-500")}
            disabled={isLocked}
            onProblem={problemOf(`fact-${key}`)}
            value={facts[key] as number | null}
            onChange={(value) => {
              setFacts({ [key]: value });
            }}
          />
        </label>
      ))}
      <dl className="flex basis-full flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground">
        {known.map(([key, name]) => (
          <div key={key} className="flex gap-1">
            <dt>{name}:</dt>
            <dd>
              <button
                type="button"
                title="Show in the Reviewed fields"
                className="text-left text-foreground underline decoration-dotted underline-offset-4 hover:decoration-solid"
                onClick={() => {
                  showField(FIELD_OF[key]);
                }}
              >
                {text(key)}
              </button>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

// After a button that removes itself, the keyboard goes on from the item's next one.
function focusDecision(id: string) {
  requestAnimationFrame(() => {
    document
      .querySelector<HTMLElement>(`[data-decision="${id}"] button:not([data-remove])`)
      ?.focus({ preventScroll: true });
  });
}

export const decisionOf = (line: Line) =>
  line.outcome === "covered" ? `${OUTCOMES.covered}, ${money(line.net)}` : OUTCOMES[line.outcome];

// Clauses as chips that open their text; in a form they can be taken off again.
function ClauseChips({
  ids,
  quotes,
  onRemove,
}: {
  ids: string[];
  quotes: Record<string, string>;
  onRemove?: (id: string) => void;
}) {
  const { quoted, isCited, pick, quotation } = useQuotation(quotes);
  const shown = quoted !== null && ids.includes(quoted) ? quoted : null;
  return (
    <>
      <ul className="flex flex-wrap gap-1.5">
        {ids.map((id) => (
          <li key={id} className={cn("flex items-start", quotes[id] !== undefined && "w-full")}>
            <Button
              type="button"
              size="xs"
              variant={shown === id ? "secondary" : "outline"}
              aria-expanded={shown === id}
              className={cn(
                "font-mono",
                onRemove !== undefined && "rounded-r-none",
                isCited(id) && CITED,
              )}
              onClick={(e) => {
                pick(id, e.currentTarget);
              }}
            >
              {id}
            </Button>
            {onRemove !== undefined && (
              <Button
                type="button"
                size="icon-xs"
                variant="outline"
                aria-label={`Remove ${id}`}
                className="rounded-l-none border-l-0"
                onClick={() => {
                  onRemove(id);
                }}
              >
                <X aria-hidden />
              </Button>
            )}
            {quotes[id] !== undefined && <q className="ml-2 min-w-0 flex-1">{quotes[id]}</q>}
          </li>
        ))}
      </ul>
      {shown !== null && <ClauseText id={shown} quote={quotes[shown]} {...quotation} />}
    </>
  );
}

// Attaching clauses to an edit: take over one of the agent's, search, or pick in the Policy.
function ClausePicker({
  itemId,
  ids,
  quotes,
  suggested,
  onChange,
}: {
  itemId: string;
  ids: string[];
  quotes: Record<string, string>;
  suggested: string[];
  onChange: (ids: string[]) => void;
}) {
  const { choose } = useQuotation(quotes);
  const [query, setQuery] = useState("");
  const inputId = useId();
  const found = findClauses(query);
  const offered = suggested.filter((id) => !ids.includes(id));
  const add = (id: string) => {
    if (!ids.includes(id)) onChange([...ids, id]);
    setQuery("");
  };
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={inputId}>
        Policy clauses <span className="text-muted-foreground">(optional)</span>
      </label>
      {ids.length > 0 && (
        <ClauseChips
          ids={ids}
          quotes={quotes}
          onRemove={(id) => {
            onChange(ids.filter((i) => i !== id));
          }}
        />
      )}
      <div className="flex gap-2">
        <Input
          id={inputId}
          className="h-8"
          autoComplete="off"
          placeholder="Search by number or words, such as III.B or jewelry"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              // Takes the first match, and doesn't save the edit.
              e.preventDefault();
              const first = found[0]?.id;
              if (first != null) add(first);
            } else if (e.key === "Escape" && query !== "") {
              e.stopPropagation();
              setQuery("");
            }
          }}
        />
        {choose !== undefined && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={(e) => {
              choose(ids.at(-1) ?? suggested[0] ?? "III.A", e.currentTarget, itemId);
            }}
          >
            <BookOpen aria-hidden /> Choose in the Policy
          </Button>
        )}
      </div>
      {query.trim() !== "" && (
        <ul aria-label="Matching clauses" className="rounded-md border bg-background">
          {found.length === 0 && (
            <li className="px-3 py-2 text-muted-foreground">No clause matches.</li>
          )}
          {found.map((c) => (
            <li key={c.id} className="border-b last:border-0">
              <button
                type="button"
                className="flex w-full gap-3 px-3 py-1.5 text-left hover:bg-muted focus-visible:bg-muted"
                onClick={() => {
                  if (c.id !== null) add(c.id);
                }}
              >
                <span className="w-20 shrink-0 font-mono text-xs leading-5">{c.id}</span>
                <span className="line-clamp-2">{c.text}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {offered.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
          The agent cited:
          {offered.map((id) => (
            <Button
              key={id}
              type="button"
              size="xs"
              variant="ghost"
              aria-label={`Add ${id}`}
              className="font-mono"
              onClick={() => {
                add(id);
              }}
            >
              <Plus aria-hidden /> {id}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}

// Three ways to change your mind in a row of the sheet, to compare (?row=).
export const ROW_WAYS = {
  x: "Pencil becomes X",
  fold: "Pencil folds, keeps text",
  strip: "Save and Cancel in a line",
};
export type RowWay = keyof typeof ROW_WAYS;

// In the sheet the row leads: it knows where the focus came from, and whether it was open.
export const RowEditContext = createContext<{
  way: RowWay;
  onStart: () => void;
  onCancel: () => void;
  onSaved: () => void;
  onReset: () => void;
} | null>(null);

// What an open edit would do, or what keeps it from being saved.
export function draftState(line: Line, sim: Sim) {
  const id = line.item.id;
  const edit = sim.drafts[id];
  if (edit === undefined) return null;
  const after = sim.settlementWith(id, edit);
  const lineAfter = after?.lines.find((l) => l.item.id === id);
  // A new reason or clause alone is an edit too: the same decision, better supported.
  const isUnchanged = JSON.stringify(sim.edits[id] ?? firstEdit(line)) === JSON.stringify(edit);
  const problem = sim.isOutdated
    ? "Items or facts changed. Ask again first."
    : isUnchanged
      ? "Nothing changed yet"
      : editProblem(edit, line.item);
  const text =
    problem ??
    (lineAfter === undefined
      ? ""
      : `After saving: ${decisionOf(lineAfter)} (now ${decisionOf(line)})${
          after?.payable == null ? "" : ` · settlement ${money(after.payable)}`
        }`);
  return { isUnchanged, problem, text };
}

// The form of an open edit. Nothing outside it changes before Save.
export function EditFields({
  line,
  agent,
  sim,
  onDone,
}: {
  line: Line;
  agent: Line;
  sim: Sim;
  onDone?: () => void;
}) {
  const id = line.item.id;
  const row = useContext(RowEditContext);
  const edit = sim.drafts[id];
  const state = draftState(line, sim);
  if (edit === undefined || state === null) return null;
  const { isUnchanged, problem, text } = state;
  const set = (changes: Partial<Edit>) => {
    sim.setDraft(id, { ...edit, ...changes });
  };
  const close = () => {
    onDone?.();
    focusDecision(id);
  };
  const cancel = () => {
    if (row !== null) {
      row.onCancel();
      return;
    }
    sim.cancelEdit(id);
    close();
  };
  return (
    <form
      aria-label="Edit this decision"
      className="flex w-full flex-col gap-3 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        if (problem !== null) return;
        sim.saveEdit(id);
        if (row === null) close();
        else row.onSaved();
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
          e.preventDefault();
          e.currentTarget.requestSubmit();
        }
        // In the sheet the row answers Escape.
        if (e.key !== "Escape" || row !== null) return;
        // Escape would leave the Claim. It closes an untouched form, but never drops typed text.
        e.stopPropagation();
        if (isUnchanged) cancel();
      }}
    >
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1">
          Outcome
          <NativeSelect
            // The sheet says when: unfolding a row again isn't starting to edit.
            autoFocus={row === null}
            size="sm"
            value={edit.outcome}
            onChange={(e) => {
              set({ outcome: e.target.value as Outcome });
            }}
          >
            {Object.entries(OUTCOMES).map(([key, name]) => (
              <NativeSelectOption key={key} value={key} disabled={key === "undetermined"}>
                {name}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </label>
        {edit.outcome === "covered" && (
          <>
            <label className="flex flex-col gap-1">
              Coverage
              <NativeSelect
                size="sm"
                value={edit.side}
                onChange={(e) => {
                  set({ side: e.target.value as "A" | "B" });
                }}
              >
                <NativeSelectOption value="A">{SIDES.A}</NativeSelectOption>
                <NativeSelectOption value="B">{SIDES.B}</NativeSelectOption>
              </NativeSelect>
            </label>
            <label className="flex flex-col gap-1">
              Depreciation
              <Input
                className="h-8 w-28 text-right tabular-nums"
                inputMode="decimal"
                placeholder="$0"
                value={edit.depreciation}
                onChange={(e) => {
                  set({ depreciation: e.target.value });
                }}
              />
            </label>
          </>
        )}
        {edit.outcome === "covered" && edit.side === "B" && (
          <label className="flex h-8 items-center gap-2">
            <input
              type="checkbox"
              checked={edit.isSpecial}
              onChange={(e) => {
                set({ isSpecial: e.target.checked });
              }}
            />
            Shares the $2,500 special limit
          </label>
        )}
      </div>
      <label className="flex flex-col gap-1">
        Your reasoning
        <textarea
          rows={2}
          className="field-sizing-content min-h-16 w-full resize-none rounded-md border border-input bg-background px-3 py-1.5 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          placeholder="Why you decide this, in your own words"
          value={edit.reason}
          onChange={(e) => {
            set({ reason: e.target.value });
          }}
        />
      </label>
      <ClausePicker
        itemId={id}
        ids={edit.clauses}
        quotes={edit.quotes}
        suggested={
          sim.isByHand
            ? []
            : [...agent.clauses, ...(agent.howClause === null ? [] : [agent.howClause])]
        }
        onChange={(clauses) => {
          // A clause taken off takes its words with it.
          const quotes = Object.fromEntries(
            Object.entries(edit.quotes).filter(([clauseId]) => clauses.includes(clauseId)),
          );
          set({ clauses, quotes });
        }}
      />
      {row?.way === "strip" ? (
        // Enter in a field still saves; the buttons are in the row's line.
        <button type="submit" hidden disabled={problem !== null} />
      ) : (
        <>
          <p className="text-xs text-muted-foreground" aria-live="polite">
            {text}
          </p>
          <div className="flex items-center gap-2">
            <Button size="xs" type="submit" disabled={problem !== null}>
              Save
            </Button>
            <Button size="xs" type="button" variant="outline" data-cancel={id} onClick={cancel}>
              {row?.way === "fold" && !isUnchanged ? "Discard" : "Cancel"}
            </Button>
          </div>
        </>
      )}
    </form>
  );
}

export function EditButton({
  line,
  sim,
  children = "Edit",
}: {
  line: Line;
  sim: Sim;
  children?: string;
}) {
  const row = useContext(RowEditContext);
  if (sim.isLocked || sim.isOutdated || sim.drafts[line.item.id] !== undefined) return null;
  return (
    <Button
      size="xs"
      variant="outline"
      onClick={() => {
        sim.startEdit(line);
        row?.onStart();
      }}
    >
      {children}
    </Button>
  );
}

// A saved edit: both decisions side by side, and only below them the way back.
export function EditedDecision({ line, agent, sim }: { line: Line; agent: Line; sim: Sim }) {
  const id = line.item.id;
  const row = useContext(RowEditContext);
  const edit = sim.edits[id];
  if (edit === undefined) return null;
  const without = sim.settlementWith(id, null);
  const now = sim.settlement?.payable ?? null;
  const change = without?.payable == null || now === null ? null : now - without.payable;
  const amount = (l: Line, n: number) => (l.outcome === "covered" ? money(n) : "—");
  const special = (l: Line) => (l.group === "special" ? "Yes" : "No");
  const rows: [string, string, string][] = [
    ["Outcome", OUTCOMES[agent.outcome], OUTCOMES[line.outcome]],
    [
      "Coverage",
      agent.outcome === "covered" ? SIDES[agent.side] : "—",
      line.outcome === "covered" ? SIDES[line.side] : "—",
    ],
    ["Depreciation", amount(agent, agent.depreciation), amount(line, line.depreciation)],
    ...(agent.group === line.group
      ? []
      : [["Shares the $2,500 limit", special(agent), special(line)] as [string, string, string]]),
    ["After depreciation", amount(agent, agent.net), amount(line, line.net)],
  ];
  return (
    <div className="flex w-full flex-col gap-3 text-sm">
      {sim.isByHand ? (
        <p>{decisionOf(line)}</p>
      ) : (
        <table className="w-full max-w-md text-left">
          <thead className="text-xs text-muted-foreground">
            <tr className="border-b">
              <td />
              <th className="py-1 pr-3 text-right font-medium">The agent</th>
              <th className="py-1 text-right font-medium">You</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, theirs, yours]) => (
              <tr key={name} className="border-b last:border-0">
                <th className="py-1 pr-3 font-normal text-muted-foreground">{name}</th>
                <td className="py-1 pr-3 text-right tabular-nums">{theirs}</td>
                <td
                  className={cn(
                    "py-1 text-right tabular-nums",
                    theirs !== yours && "font-semibold",
                  )}
                >
                  {yours}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {!sim.isByHand && change !== null && now !== null && (
        <p>
          {change === 0
            ? "This edit doesn't change the settlement."
            : `This edit ${change > 0 ? "adds" : "takes"} ${money(Math.abs(Math.round(change * 100) / 100))} ${change > 0 ? "to" : "off"} the settlement, now ${money(now)}.`}
        </p>
      )}
      <div className="flex flex-col items-start gap-2">
        <h3 className="text-xs font-medium text-muted-foreground">Your reasoning</h3>
        <p className="whitespace-pre-line">{edit.reason}</p>
        {edit.clauses.length > 0 && <ClauseChips ids={edit.clauses} quotes={edit.quotes} />}
      </div>
      {!sim.isLocked && (
        <div className="flex flex-wrap items-center gap-2">
          <EditButton line={line} sim={sim}>
            {sim.isByHand ? "Change" : "Change your edit"}
          </EditButton>
          <Button
            size="xs"
            variant="outline"
            onClick={() => {
              sim.resetEdit(id);
              if (row === null) focusDecision(id);
              else row.onReset();
            }}
          >
            {sim.isByHand ? "Clear" : "Reset to the agent's decision"}
          </Button>
        </div>
      )}
    </div>
  );
}

// One item's decision in its three states: as recommended, being edited, edited.
export function Decision({
  line,
  agent,
  sim,
  children,
}: {
  line: Line;
  agent: Line;
  sim: Sim;
  children?: ReactNode;
}) {
  const id = line.item.id;
  const isEditing = sim.drafts[id] !== undefined;
  const isEdited = sim.edits[id] !== undefined;
  // The sheet says it in the row's own line, where folding doesn't hide it.
  const hasNotices = useContext(RowEditContext) === null;
  const ref = useRef<HTMLDivElement>(null);
  const shown = useRef({ isEditing, isEdited });
  // Each state has another height: keep its buttons clear of the bar at the bottom.
  useEffect(() => {
    if (shown.current.isEditing === isEditing && shown.current.isEdited === isEdited) return;
    shown.current = { isEditing, isEdited };
    ref.current?.scrollIntoView({ block: "nearest" });
  }, [isEditing, isEdited]);
  return (
    <div ref={ref} data-decision={id} className="flex w-full flex-col items-start gap-3">
      {hasNotices &&
        !isEditing &&
        sim.discarded[id] !== undefined &&
        !sim.isLocked &&
        !sim.isOutdated && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            Your typing was discarded.
            <Button
              size="xs"
              variant="outline"
              onClick={() => {
                sim.undoDiscard(id);
              }}
            >
              Undo
            </Button>
          </p>
        )}
      {isEditing ? (
        <EditFields line={line} agent={agent} sim={sim} />
      ) : isEdited ? (
        <EditedDecision line={line} agent={agent} sim={sim} />
      ) : (
        <>
          {hasNotices && sim.undo[id] !== undefined && !sim.isLocked && (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              {sim.isByHand ? "Your decision was cleared." : "Back to the agent's decision."}
              <Button
                size="xs"
                variant="outline"
                onClick={() => {
                  sim.undoReset(id);
                  focusDecision(id);
                }}
              >
                Undo
              </Button>
            </p>
          )}
          <EditButton line={line} sim={sim}>
            {sim.isByHand ? "Decide" : "Edit this decision"}
          </EditButton>
        </>
      )}
      {children}
    </div>
  );
}

// Asking, asking again with a note, and what a run says while it goes on.
export function AskControl({
  sim,
  isProminent = true,
  problem = sim.askProblem,
  onAsk,
}: {
  sim: Sim;
  isProminent?: boolean;
  // Why asking has to wait.
  problem?: string | null;
  onAsk?: () => void;
}) {
  const [isAsking, setIsAsking] = useState(false);
  const [note, setNote] = useState("");
  if (sim.isLocked || sim.run !== null) return null;
  const lost = new Set([...Object.keys(sim.edits), ...sim.unsaved]).size;
  const work = `${lost} ${sim.isByHand ? "decision" : "edit"}${lost === 1 ? "" : "s"}`;
  const isAgain = sim.latest !== null;
  const name = isAgain || sim.failure !== null ? "Ask again" : "Ask for a recommendation";
  const hasForm = isAgain || lost > 0;
  const ask = () => {
    sim.ask(note);
    setIsAsking(false);
    setNote("");
    onAsk?.();
  };
  if (hasForm && isAsking) {
    return (
      <form
        className="flex flex-wrap items-center justify-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (problem === null) ask();
        }}
        onKeyDown={(e) => {
          if (e.key !== "Escape") return;
          e.stopPropagation();
          setIsAsking(false);
        }}
      >
        {lost > 0 && (
          <span className="text-sm text-amber-700 dark:text-amber-400">
            Asking again discards your {work}.
          </span>
        )}
        <Input
          autoFocus
          aria-label="Note for the agent"
          className="h-8 w-64"
          maxLength={300}
          placeholder="Note for the agent (optional)"
          value={note}
          onChange={(e) => {
            setNote(e.target.value);
          }}
          onKeyDown={(e) => {
            // Work is thrown away by the button that says so, not by Enter in a note.
            if (e.key === "Enter" && lost > 0) e.preventDefault();
          }}
        />
        <Button
          size="sm"
          type="submit"
          variant={lost > 0 ? "destructive" : "default"}
          disabled={problem !== null}
        >
          {lost > 0 ? `Ask again and discard ${work}` : "Ask again"}
        </Button>
        <Button
          size="sm"
          type="button"
          variant="ghost"
          onClick={() => {
            setIsAsking(false);
          }}
        >
          Cancel
        </Button>
      </form>
    );
  }
  return (
    <Button
      size="sm"
      variant={isProminent ? "default" : "outline"}
      disabled={sim.items.length === 0 || problem !== null}
      onClick={() => {
        if (hasForm) setIsAsking(true);
        else ask();
      }}
    >
      {hasForm ? `${name}…` : name}
    </Button>
  );
}

export function RunProgress({ sim }: { sim: Sim }) {
  if (sim.run === null) return null;
  return (
    <div className="flex items-center gap-3 text-sm">
      <span className="size-4 shrink-0 animate-spin rounded-full border-2 border-muted-foreground border-t-transparent" />
      <output>
        <strong className="font-medium">Preparing a recommendation…</strong> Usually one to three
        minutes. You can leave this page or keep editing, but a change to an item makes the result
        Outdated.
        {sim.run.note !== "" && <span className="block">Your note: “{sim.run.note}”</span>}
      </output>
      <span className="ml-auto text-muted-foreground tabular-nums">{clock(sim.run.seconds)}</span>
    </div>
  );
}

export function FailureNotice({
  sim,
  hasAsk = true,
  onByHand,
}: {
  sim: Sim;
  // Where a bar already has the button to ask, a second one only competes with it.
  hasAsk?: boolean;
  onByHand?: () => void;
}) {
  if (sim.failure === null || sim.isByHand) return null;
  const { itemId } = sim.failure;
  const place = sim.items.findIndex((i) => i.id === itemId);
  return (
    <Notice tone="error">
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex-1">{sim.failure.text}</span>
        {hasAsk && (
          <Button
            size="sm"
            variant="outline"
            disabled={sim.askProblem !== null}
            onClick={() => {
              sim.ask("");
            }}
          >
            Ask again
          </Button>
        )}
        {!hasAsk && itemId !== undefined && place >= 0 && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              focusField(`condition-${itemId}`);
            }}
          >
            Go to item {place + 1}
          </Button>
        )}
        <Button
          size="sm"
          variant="ghost"
          onClick={() => {
            sim.decideByHand();
            onByHand?.();
          }}
        >
          Decide by hand
        </Button>
      </div>
    </Notice>
  );
}

export function proposeLabel(sim: Sim): string {
  if (sim.isByHand) return "Propose this settlement";
  return sim.editCount === 0
    ? "Accept recommendation"
    : `Propose with ${sim.editCount} ${sim.editCount === 1 ? "edit" : "edits"}`;
}

export function ComparisonText({
  total,
  isIncomplete,
}: {
  total: CoverageTotal;
  isIncomplete: boolean;
}) {
  if (total.claimed === null || total.payable === null) return null;
  const more = Math.round((total.payable - total.claimed) * 100) / 100;
  return (
    <span className="text-xs text-muted-foreground">
      Claimed {money(total.claimed)}
      {isIncomplete
        ? " · comparison incomplete"
        : more > 0
          ? ` · ${money(more)} more than claimed: FEMA expects a supplemental Proof of Loss`
          : ` · ${money(-more)} less than claimed`}
    </span>
  );
}

export function itemFacts(item: Item): string {
  return [
    LOCATIONS[item.location],
    item.age === null ? "age not given" : `${item.age} years old`,
    ...(item.condition === "" ? [] : [item.condition]),
  ].join(" · ");
}
