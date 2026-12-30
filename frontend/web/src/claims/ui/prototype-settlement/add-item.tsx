// PROTOTYPE (throwaway): three ways to add Damaged Items to the sheet, to compare (?add=).
// All start from one button, and nothing typed is lost by a single press.
import { cn } from "cn";
import { Plus } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

import { type Item, type Location, LOCATIONS, money, readNumber } from "./model";
import { focusOn, LocationSelect, ProblemText } from "./parts";
import type { Sim } from "./use-settlement-sim";

export const ADD_WAYS = {
  row: "Add: a new row",
  form: "Add: a form",
  list: "Add: a list",
};
export type AddWay = keyof typeof ADD_WAYS;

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
  list: string;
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
export function useAdding(sim: Sim, way: AddWay) {
  // An empty sheet has nothing else to do.
  const [isOpen, setIsOpen] = useState(sim.items.length === 0);
  const [typed, setTyped] = useState<Typed>({
    ...BLANK,
    location: sim.items.at(-1)?.location ?? "living",
  });
  const [lost, setLost] = useState<Typed | null>(null);
  const [added, setAdded] = useState<{ ids: string[]; text: string; after: number } | null>(null);
  const [hasTried, setHasTried] = useState(false);
  const isTyping = [typed.description, typed.cost, typed.age, typed.condition, typed.list].some(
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
  const add = (items: Omit<Item, "id">[], isMore: boolean) => {
    const ids = sim.addItems(items);
    const [only] = items;
    setAdded({
      ids,
      after: sim.latest?.number ?? 0,
      text:
        items.length === 1 ? `“${only?.description ?? ""}” added.` : `${items.length} items added.`,
    });
    setLost(null);
    setHasTried(false);
    setTyped({ ...typed, ...BLANK });
    setIsOpen(isMore);
    if (isMore) showForm();
    // With no room for another, the button is off.
    else focusOn(items.length < MOST - sim.items.length ? BUTTON : "[data-add-undo]");
  };
  return {
    way,
    isOpen,
    typed,
    set: (changes: Partial<Typed>) => {
      setTyped({ ...typed, ...changes });
    },
    isTyping,
    // What the bar says while something typed isn't in the sheet yet.
    problem: isTyping
      ? `${way === "list" ? "Your list" : name === "" ? "The new item" : `“${name}”`} isn't added yet`
      : null,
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
      if (added !== null) sim.takeBack(added.ids);
      setAdded(null);
      focusOn(BUTTON);
    },
    room: MOST - sim.items.length,
    // Only a recommendation that still counts can be lost by adding.
    needsAsking: sim.latest !== null && !sim.isOutdated && !sim.isByHand && sim.run === null,
  };
}

const BLANK = { description: "", cost: "", age: "", condition: "", list: "" };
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
  const props = { sim, adding, span, isReading, onKeyDown };
  if (adding.way === "form") return <FormWay {...props} />;
  if (adding.way === "list") return <ListWay {...props} />;
  return <RowWay {...props} />;
}

type WayProps = {
  sim: Sim;
  adding: Adding;
  span: number;
  isReading: boolean;
  onKeyDown: (e: KeyboardEvent) => void;
};

function AddButton({ adding, span }: { adding: Adding; span: number }) {
  const isFull = adding.room <= 0;
  return (
    <tr className="border-b">
      <td />
      <td colSpan={span} className="py-1.5">
        <div className={cn("flex flex-wrap items-center gap-x-4 gap-y-1", PANEL)}>
          <Button size="sm" variant="ghost" data-add disabled={isFull} onClick={adding.open}>
            <Plus aria-hidden /> {adding.way === "list" ? "Add items" : "Add an item"}
          </Button>
          {isFull && <span className="text-muted-foreground">{MOST} items is the most.</span>}
          {adding.lost !== null && (
            <Said text={`Your ${adding.way === "list" ? "list" : "new item"} was discarded.`}>
              {adding.bringBack}
            </Said>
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
      [
        {
          description: typed.description.trim(),
          location: typed.location,
          cost: cost.value,
          age: age.value,
          condition: typed.condition.trim(),
        },
      ],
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

// 1: the sheet grows by a row, with the columns of the others. Enter adds it and starts the next.
function RowWay({ sim, adding, span, isReading, onKeyDown }: WayProps) {
  const { add, field, problem } = useOneItem(adding);
  const onEnter = (e: KeyboardEvent) => {
    if (e.key === "Enter") add(true);
  };
  return (
    <>
      <tr className="bg-muted/40 align-top" onKeyDown={onKeyDown}>
        <td className="pt-3 text-muted-foreground tabular-nums">{sim.items.length + 1}</td>
        <td className="py-1.5 pr-1">
          <span className="relative block">
            <Input
              {...field("description")}
              aria-label="New item: what was damaged"
              placeholder="What was damaged"
              className="h-8 bg-background"
              onKeyDown={onEnter}
            />
            {problem("description")}
          </span>
          <Input
            {...field("condition")}
            aria-label="New item: condition note"
            placeholder="Condition note (optional)"
            className="mt-1 h-7 bg-background text-xs md:text-xs"
            onKeyDown={onEnter}
          />
        </td>
        <td className="py-1.5 pr-1">
          <LocationSelect
            className="bg-background pr-7"
            value={adding.typed.location}
            onChange={(location) => {
              adding.set({ location });
            }}
          />
        </td>
        <td className="py-1.5 pr-1">
          <span className="relative block">
            <Input
              {...field("cost")}
              aria-label="New item: new cost"
              inputMode="decimal"
              placeholder="$"
              className="h-8 bg-background text-right tabular-nums"
              onKeyDown={onEnter}
            />
            {problem("cost")}
          </span>
        </td>
        <td className="py-1.5 pr-1">
          <span className="relative block">
            <Input
              {...field("age")}
              aria-label="New item: age in years"
              inputMode="numeric"
              placeholder="Years"
              className="h-8 bg-background px-2 text-right tabular-nums"
              onKeyDown={onEnter}
            />
            {problem("age")}
          </span>
        </td>
        <td
          colSpan={sim.settlement === null ? 1 : isReading ? 3 : 5}
          className={cn(sim.settlement !== null && "border-l")}
        />
      </tr>
      <EndLine
        adding={adding}
        span={span}
        onKeyDown={onKeyDown}
        text={
          <>
            {adding.added !== null && !adding.isTyping && `${adding.added.text} `}
            {adding.needsAsking ? ASK_AGAIN : "Enter adds it and starts the next."}
          </>
        }
      >
        <Button
          size="xs"
          disabled={!adding.isTyping}
          onClick={() => {
            add(true);
          }}
        >
          Add item
        </Button>
      </EndLine>
    </>
  );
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

// 2: a panel like the one that edits a decision. Every field says what it is for.
function FormWay({ adding, span, onKeyDown }: WayProps) {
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

type Read = {
  description: string;
  location: Location | null;
  cost: number | null;
  age: number | null;
  problem: string | null;
};

const PLACES: [RegExp, Location][] = [
  [/^(?:living (?:area|room)|kitchen|bedroom|bathroom|hall|inside)$/iu, "living"],
  [/^basement$/iu, "basement"],
  [/^(?:below elevated floor|enclosure|crawl ?space)$/iu, "below_elevated"],
  [/^(?:detached )?garage$/iu, "garage"],
  [/^(?:outside|outdoors|yard)$/iu, "outside"],
];

// "Sofa, living room, $2,800, 5 years", or a row copied from a spreadsheet, in any order.
function readLine(line: string): Read {
  const parts = (
    line.includes("\t")
      ? line.split("\t")
      : line.replaceAll(/(?<=\d),(?=\d{3}(?!\d))/gu, "").split(/[,;]/u)
  )
    .map((p) => p.trim())
    .filter((p) => p !== "");
  const words: string[] = [];
  const costs: string[] = [];
  const ages: string[] = [];
  const plain: string[] = [];
  let location: Location | null = null;
  for (const part of parts) {
    const place = PLACES.find(([pattern]) => pattern.test(part))?.[1];
    const years = /^(\d+) ?(?:y|yrs?|years?)(?: old)?$/iu.exec(part)?.[1];
    if (place !== undefined && location === null) location = place;
    else if (years !== undefined) ages.push(years);
    else if (/^\$ ?[\d.,]+$/u.test(part)) costs.push(part);
    else if (/^[\d.,]+$/u.test(part)) plain.push(part);
    else words.push(part);
  }
  // Bare numbers: the cost comes first, then the age, as in the sheet.
  if (costs.length === 0) costs.push(...plain.splice(0, 1));
  if (ages.length === 0) ages.push(...plain.splice(0, 1));
  const cost = readNumber(costs[0] ?? "", "cost");
  const age = readNumber(ages[0] ?? "", "age");
  const description = words.join(", ");
  let problem: string | null = null;
  if (description === "") problem = "Say what was damaged";
  else if (costs.length === 0) problem = "Add a cost";
  else if (plain.length > 0 || costs.length > 1 || ages.length > 1) problem = "Too many numbers";
  else problem = cost.problem ?? age.problem;
  return { description, location, cost: cost.value, age: age.value, problem };
}

function readList(text: string): Read[] {
  return text
    .split("\n")
    .filter((line, i) => {
      // A spreadsheet's own headings come along when it is copied.
      const isHeading = i === 0 && !/\d/u.test(line) && /cost|price/iu.test(line);
      return line.trim() !== "" && !isHeading;
    })
    .map(readLine);
}

const EXAMPLE = `Sofa, living room, $2,800, 5 years
Desk lamp, $60
Garage door, garage, $4,800, 10 years`;

// 3: many at once, typed or pasted from an estimate; what was understood is shown before it counts.
function ListWay({ adding, span, onKeyDown }: WayProps) {
  const { typed, room } = adding;
  const items = readList(typed.list);
  const wrong = items.filter((i) => i.problem !== null).length;
  const total = items.reduce((n, i) => n + (i.cost ?? 0), 0);
  const isOver = items.length > room;
  const canAdd = items.length > 0 && wrong === 0 && !isOver;
  const add = () => {
    if (!canAdd) return;
    adding.add(
      items.map((i) => ({
        description: i.description,
        location: i.location ?? typed.location,
        cost: i.cost ?? 0,
        age: i.age,
        condition: "",
      })),
      false,
    );
  };
  let text = "";
  if (isOver) text = `Only ${room} more ${room === 1 ? "fits" : "fit"}: ${MOST} items is the most.`;
  else if (wrong > 0) text = `Correct ${wrong} ${wrong === 1 ? "line" : "lines"} first.`;
  else if (items.length > 0)
    text = `${money(total)} to replace.${adding.needsAsking ? ` ${ASK_AGAIN}` : ""}`;
  else if (adding.needsAsking) text = ASK_AGAIN;
  return (
    <>
      <tr className="bg-muted/40" onKeyDown={onKeyDown}>
        <td />
        <td colSpan={span} className="p-3 pb-1.5">
          <div className={cn("grid items-start gap-6 lg:grid-cols-2", PANEL)}>
            <div className="flex flex-col gap-3">
              <label className="flex flex-col gap-1">
                One item per line
                <textarea
                  data-new="description"
                  rows={6}
                  wrap="off"
                  aria-describedby="add-list-hint"
                  className="field-sizing-content max-h-72 min-h-36 w-full resize-none overflow-auto rounded-md border border-input bg-background px-3 py-1.5 leading-7 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                  placeholder={EXAMPLE}
                  value={typed.list}
                  onChange={(e) => {
                    adding.set({ list: e.target.value });
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) add();
                  }}
                />
              </label>
              <p id="add-list-hint" className="text-xs text-muted-foreground">
                What was damaged and its cost; the place and the age if you know them. Rows copied
                from a spreadsheet work too.
              </p>
              <label className="flex flex-wrap items-center gap-2">
                Lines without a place were in
                <LocationSelect
                  className="bg-background"
                  value={typed.location}
                  onChange={(location) => {
                    adding.set({ location });
                  }}
                />
              </label>
            </div>
            <div className="flex flex-col gap-1">
              <h3 id="add-list-read">Will be added</h3>
              {items.length === 0 ? (
                <p className="py-1.5 text-muted-foreground">
                  Your lines show up here as items, so you can check them first.
                </p>
              ) : (
                // A long list scrolls here, so that its buttons stay in view.
                <div className="max-h-80 overflow-y-auto">
                  <table aria-labelledby="add-list-read" className="w-full">
                    <thead className="sr-only">
                      <tr>
                        <th>Damaged Item</th>
                        <th>Location</th>
                        <th>New cost</th>
                        <th>Age</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((item, i) => (
                        // oxlint-disable-next-line react/no-array-index-key -- a line is its place
                        <tr key={i} className="border-b align-top last:border-0">
                          <td className="py-1.5 pr-3">
                            {item.description === "" ? "—" : item.description}
                            {item.problem !== null && (
                              <div className="text-xs text-destructive">{item.problem}</div>
                            )}
                          </td>
                          <td
                            className={cn(
                              "py-1.5 pr-3",
                              item.location === null && "text-muted-foreground",
                            )}
                          >
                            {LOCATIONS[item.location ?? typed.location]}
                          </td>
                          <td className="py-1.5 pr-3 text-right tabular-nums">
                            {item.cost === null ? "—" : money(item.cost)}
                          </td>
                          <td className="py-1.5 text-right whitespace-nowrap tabular-nums">
                            {item.age === null
                              ? "No age"
                              : `${item.age} ${item.age === 1 ? "year" : "years"}`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </td>
      </tr>
      <EndLine adding={adding} span={span} onKeyDown={onKeyDown} text={text}>
        <Button size="xs" disabled={!canAdd} onClick={add}>
          {items.length === 0
            ? "Add items"
            : `Add ${items.length} ${items.length === 1 ? "item" : "items"}`}
        </Button>
      </EndLine>
    </>
  );
}
