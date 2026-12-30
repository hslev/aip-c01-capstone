// PROTOTYPE (throwaway): adding a Damaged Item to the sheet. The form opens from a button under
// the last item, and nothing typed is lost by a single press.
import { cn } from "cn";
import { Plus } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

import { type Item, type Location, readNumber } from "./model";
import { focusOn, LocationSelect, ProblemText } from "./parts";
import type { Sim } from "./use-settlement-sim";

const MOST = 30;
const FIRST = '[data-new="description"]';
const BUTTON = "[data-add]";
// The last item's Enter goes here: the open form, or the button that opens it.
export const NEXT_ITEM = `${FIRST}, ${BUTTON}`;

type Typed = {
  description: string;
  location: Location;
  cost: string;
  age: string;
  condition: string;
};
type Key = "description" | "cost" | "age";

export type Adding = ReturnType<typeof useAdding>;

// The line that ends the form has to clear the bar too.
function showForm() {
  requestAnimationFrame(() => {
    document.querySelector("[data-add-cancel]")?.scrollIntoView({ block: "nearest" });
    const first = document.querySelector<HTMLElement>(FIRST);
    first?.scrollIntoView({ block: "nearest" });
    first?.focus({ preventScroll: true });
  });
}

// Lives in the sheet, which has to know what is typed when the Adjuster asks or leaves.
export function useAdding(sim: Sim) {
  // An empty sheet has nothing else to do.
  const [isOpen, setIsOpen] = useState(sim.items.length === 0);
  const [typed, setTyped] = useState<Typed>({
    ...BLANK,
    location: sim.items.at(-1)?.location ?? "living",
  });
  const [lost, setLost] = useState<Typed | null>(null);
  const [added, setAdded] = useState<{ id: string; text: string; after: number } | null>(null);
  const [hasTried, setHasTried] = useState(false);
  const isTyping = [typed.description, typed.cost, typed.age, typed.condition].some(
    (t) => t.trim() !== "",
  );
  const name = typed.description.trim();
  const open = () => {
    sim.askRemoval(null);
    setIsOpen(true);
    setAdded(null);
    showForm();
  };
  const close = () => {
    setIsOpen(false);
    setHasTried(false);
    if (isTyping) setLost(typed);
    setTyped({ ...typed, ...BLANK });
    focusOn(isTyping ? "[data-add-undo]" : BUTTON);
  };
  const add = (item: Omit<Item, "id">, isMore: boolean) => {
    const id = sim.addItem(item);
    setAdded({ id, text: `“${item.description}” added.`, after: sim.latest?.number ?? 0 });
    setLost(null);
    setHasTried(false);
    setTyped({ ...typed, ...BLANK });
    setIsOpen(isMore);
    if (isMore) showForm();
    // With no room for another, the button is off.
    else focusOn(sim.items.length + 1 < MOST ? BUTTON : "[data-add-undo]");
  };
  return {
    isOpen,
    typed,
    set: (changes: Partial<Typed>) => {
      setTyped({ ...typed, ...changes });
    },
    isTyping,
    // What the bar says while something typed isn't in the sheet yet.
    problem: isTyping ? `${name === "" ? "The new item" : `“${name}”`} isn't added yet` : null,
    open,
    close,
    add,
    hasTried,
    setHasTried,
    lost,
    bringBack: () => {
      if (lost !== null) setTyped(lost);
      setLost(null);
      setIsOpen(true);
      showForm();
    },
    // Once the agent was asked about it, it's an item like the others.
    added: sim.run === null && added?.after === (sim.latest?.number ?? 0) ? added : null,
    takeBack: () => {
      if (added !== null) sim.takeBack(added.id);
      setAdded(null);
      focusOn(BUTTON);
    },
    room: MOST - sim.items.length,
    // Only a recommendation that still counts can be lost by adding.
    needsAsking: sim.latest !== null && !sim.isOutdated && !sim.isByHand && sim.run === null,
  };
}

const BLANK = { description: "", cost: "", age: "", condition: "" };
const ASK_AGAIN = "You'll have to ask the agent again.";
const PANEL = "max-lg:sticky max-lg:left-3 max-lg:w-[calc(100vw-7rem)]";

export function AddItem({
  sim,
  adding,
  isReading,
}: {
  sim: Sim;
  adding: Adding;
  isReading: boolean;
}) {
  const span = sim.settlement === null ? 5 : isReading ? 7 : 9;
  if (!adding.isOpen) return <AddButton adding={adding} span={span} />;
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key !== "Escape") return;
    // Escape would leave the Claim. Typed text isn't dropped by a key; Enter then does it.
    e.stopPropagation();
    if (adding.isTyping) focusOn("[data-add-cancel]");
    else adding.close();
  };
  return <ItemForm adding={adding} span={span} onKeyDown={onKeyDown} />;
}

function AddButton({ adding, span }: { adding: Adding; span: number }) {
  const isFull = adding.room <= 0;
  return (
    <tr className="border-b">
      <td />
      <td colSpan={span} className="py-1.5">
        <div className={cn("flex flex-wrap items-center gap-x-4 gap-y-1", PANEL)}>
          <Button size="sm" variant="ghost" data-add disabled={isFull} onClick={adding.open}>
            <Plus aria-hidden /> Add an item
          </Button>
          {isFull && <span className="text-muted-foreground">{MOST} items is the most.</span>}
          {adding.lost !== null && (
            <Said text="Your new item was discarded.">{adding.bringBack}</Said>
          )}
          {adding.lost === null && adding.added !== null && (
            <Said text={adding.added.text}>{adding.takeBack}</Said>
          )}
        </div>
      </td>
    </tr>
  );
}

function Said({ text, children }: { text: string; children: () => void }) {
  return (
    <p className="flex items-center gap-2 text-muted-foreground">
      <span role="status">{text}</span>
      <Button
        size="xs"
        variant="outline"
        data-add-undo
        aria-label={`Undo: ${text}`}
        onClick={children}
      >
        Undo
      </Button>
    </p>
  );
}

// The same line that ends an edit: what will happen, the way out, the way on.
function EndLine({
  adding,
  span,
  text,
  onKeyDown,
  children,
}: {
  adding: Adding;
  span: number;
  text: ReactNode;
  onKeyDown: (e: KeyboardEvent) => void;
  children: ReactNode;
}) {
  return (
    <tr className="border-b bg-muted/40 text-muted-foreground" onKeyDown={onKeyDown}>
      <td />
      <td colSpan={span} className="px-3 py-1.5">
        <div className={cn("flex flex-wrap items-center justify-end gap-2", PANEL)}>
          <p className="mr-2 text-xs" role="status">
            {text}
          </p>
          <Button size="xs" variant="outline" data-add-cancel onClick={adding.close}>
            {adding.isTyping ? "Cancel" : "Close"}
          </Button>
          {children}
        </div>
      </td>
    </tr>
  );
}

// One item's fields, read and checked. The first wrong one says so once Add was tried.
function useOneItem(adding: Adding) {
  const { typed } = adding;
  const cost = readNumber(typed.cost, "cost");
  const age = readNumber(typed.age, "age");
  const problems: Record<Key, string | null> = {
    description: typed.description.trim() === "" ? "Say what was damaged" : null,
    cost: cost.problem,
    age: age.problem,
  };
  const wrong = (["description", "cost", "age"] as const).find((key) => problems[key] !== null);
  const add = (isMore: boolean) => {
    if (wrong !== undefined || cost.value === null) {
      adding.setHasTried(true);
      focusOn(`[data-new="${wrong ?? "cost"}"]`);
      return;
    }
    adding.add(
      {
        description: typed.description.trim(),
        location: typed.location,
        cost: cost.value,
        age: age.value,
        condition: typed.condition.trim(),
      },
      // The last one that fits is the last one.
      isMore && adding.room > 1,
    );
  };
  const field = (key: Key | "condition") => ({
    "data-new": key,
    "aria-invalid": adding.hasTried && wrong === key,
    value: typed[key],
    onChange: (e: { target: { value: string } }) => {
      adding.set({ [key]: e.target.value });
    },
  });
  const problem = (key: Key) =>
    adding.hasTried && wrong === key && <ProblemText>{problems[key] ?? ""}</ProblemText>;
  return { add, field, problem };
}

function Labelled({
  label,
  hint,
  className,
  children,
}: {
  label: string;
  hint?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <label className={cn("flex flex-col gap-1", className)}>
      {label}
      <span className="relative block">{children}</span>
      {hint !== undefined && <span className="text-xs text-muted-foreground">{hint}</span>}
    </label>
  );
}

// A panel like the one that edits a decision. Every field says what it is for.
function ItemForm({
  adding,
  span,
  onKeyDown,
}: {
  adding: Adding;
  span: number;
  onKeyDown: (e: KeyboardEvent) => void;
}) {
  const { add, field, problem } = useOneItem(adding);
  return (
    <>
      <tr className="bg-muted/40" onKeyDown={onKeyDown}>
        <td />
        <td colSpan={span} className="p-3 pb-1.5">
          <form
            id="add-item"
            aria-label="Add an item"
            className={cn("grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-4", PANEL)}
            onSubmit={(e) => {
              e.preventDefault();
              add(false);
            }}
          >
            <Labelled
              label="What was damaged"
              hint="One thing, with how many or how much: “Drywall, 620 sq ft”."
              className="sm:col-span-2"
            >
              <Input {...field("description")} className="h-8 bg-background" />
              {problem("description")}
            </Labelled>
            <Labelled
              label="Condition before the flood (optional)"
              hint="Worn or damaged already? It can raise the depreciation."
              className="sm:col-span-2"
            >
              <Input {...field("condition")} className="h-8 bg-background" />
            </Labelled>
            <Labelled
              label="Where it was"
              hint="Decides much of what the Policy covers."
              className="sm:col-span-2 lg:col-span-1"
            >
              <LocationSelect
                className="w-full bg-background"
                value={adding.typed.location}
                onChange={(location) => {
                  adding.set({ location });
                }}
              />
            </Labelled>
            <Labelled label="New cost" hint="What it costs to replace today.">
              <Input
                {...field("cost")}
                inputMode="decimal"
                placeholder="$"
                className="h-8 bg-background text-right tabular-nums"
              />
              {problem("cost")}
            </Labelled>
            <Labelled label="Age in years (optional)" hint="Leave blank if nobody knows.">
              <Input
                {...field("age")}
                inputMode="numeric"
                className="h-8 bg-background text-right tabular-nums"
              />
              {problem("age")}
            </Labelled>
          </form>
        </td>
      </tr>
      <EndLine
        adding={adding}
        span={span}
        onKeyDown={onKeyDown}
        text={
          <>
            {adding.added !== null && !adding.isTyping && `${adding.added.text} `}
            {adding.needsAsking && ASK_AGAIN}
          </>
        }
      >
        <Button
          size="xs"
          variant="outline"
          disabled={!adding.isTyping}
          onClick={() => {
            add(true);
          }}
        >
          Add and start another
        </Button>
        <Button size="xs" type="submit" form="add-item" disabled={!adding.isTyping}>
          Add item
        </Button>
      </EndLine>
    </>
  );
}
