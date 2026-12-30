// PROTOTYPE (throwaway): the whole Policy beside the sheet, opened on request at a cited
// clause, to see where it stands and what is around it.
import { cn } from "cn";
import { X } from "lucide-react";
import {
  createContext,
  type ReactNode,
  type RefObject,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";

import { Button } from "@/shared/ui/button";
import { NativeSelect, NativeSelectOption } from "@/shared/ui/native-select";

import { ARTICLES, clause, POLICY, POLICY_EDITION, trail } from "./policy";
import type { Sim } from "./use-settlement-sim";

// The words cited in the clause, and the item whose edit wants clauses.
type Asked = { quote?: string | undefined; itemId?: string; others?: string[] };
type Reader = {
  // The clause on show, or null while the Policy is closed.
  cited: string | null;
  // Which place in the sheet asked last; stays after closing.
  origin: string | null;
  show: (id: string, origin: string, from: HTMLElement, more?: Asked) => void;
};
// null where a page has no reader of this kind.
const PolicyReaderContext = createContext<Reader | null>(null);

// One place that cites clauses. A clause is read in one spot at a time: quoted here while the
// Policy is closed, in the Policy while it is open. Closing brings the quotations back, and
// with them the clause read last.
export function useQuotation(quotes: Record<string, string> = {}, others: string[] = []) {
  const reader = useContext(PolicyReaderContext);
  const origin = useId();
  const [open, setOpen] = useState<{ id: string; isByHand: boolean } | null>(null);
  const button = useRef<HTMLElement | null>(null);
  const isReading = reader !== null && reader.cited !== null;
  const isKept = open !== null && (open.isByHand || reader?.origin === origin);
  const quoted = !isReading && isKept ? open.id : null;
  return {
    quoted,
    isCited: (id: string) => isReading && reader.cited === id && reader.origin === origin,
    pick: (id: string, from: HTMLElement) => {
      button.current = from;
      if (isReading) {
        // What was quoted here before comes back only if it is the same clause.
        setOpen({ id, isByHand: open?.isByHand === true && open.id === id });
        reader.show(id, origin, from, { quote: quotes[id], others });
      } else if (quoted === id) {
        setOpen(null);
      } else {
        setOpen({ id, isByHand: true });
        // Clear of the bar at the bottom.
        requestAnimationFrame(() => {
          document
            .querySelector(`[data-quotation="${origin}"]`)
            ?.scrollIntoView({ block: "nearest" });
        });
      }
    },
    // Straight to the Policy, to pick clauses for an item's edit.
    choose:
      reader === null
        ? undefined
        : (id: string, from: HTMLElement, itemId: string) => {
            button.current = from;
            setOpen(null);
            reader.show(id, origin, from, { itemId, quote: quotes[id] });
          },
    // For the quotation itself.
    quotation: {
      "data-quotation": origin,
      onShow:
        reader === null || quoted === null
          ? undefined
          : () => {
              if (button.current !== null)
                reader.show(quoted, origin, button.current, { quote: quotes[quoted], others });
            },
    },
  };
}

// Fades from one layout to the other, instead of a jump.
function change(update: () => void, then?: () => void) {
  const isCalm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (isCalm || !("startViewTransition" in document)) {
    flushSync(update);
    then?.();
    return;
  }
  document.startViewTransition(() => {
    flushSync(update);
    then?.();
  });
}

function isOnScreen(element: HTMLElement): boolean {
  const { top, bottom } = element.getBoundingClientRect();
  return element.isConnected && bottom > 0 && top < window.innerHeight;
}

// Room for both: the page's margins first, then a tighter sheet. Below that, docked at the
// bottom, where it covers no column.
const BESIDE =
  "xl:mx-[max(-11.5rem,calc((72rem-100vw)/2))] xl:grid xl:grid-cols-[minmax(0,1fr)_22rem] xl:gap-4";

// The open edit that clauses can be attached to from the Policy.
type Citing = {
  name: string;
  ids: string[];
  quotes: Record<string, string>;
  onToggle: (id: string) => void;
  onQuote: (picked: Picked[]) => void;
};
// Words dragged over in one clause; null is all of it.
type Picked = { id: string; quote: string | null };

export function WithPolicyReader({
  sim,
  children,
}: {
  sim: Sim;
  children: (isReading: boolean) => ReactNode;
}) {
  const [citeFor, setCiteFor] = useState<string | null>(null);
  // `times` tells a second request for the same clause from the first.
  const [request, setRequest] = useState<{
    id: string;
    times: number;
    quote: string | undefined;
    others: string[];
  } | null>(null);
  const [origin, setOrigin] = useState<string | null>(null);
  const asked = useRef<HTMLElement | null>(null);
  const held = useRef<{ element: Element; top: number } | null>(null);
  const isReading = request !== null;

  // The sheet changes its width and its quotations; what the Adjuster looks at stays put.
  useLayoutEffect(() => {
    if (held.current?.element.isConnected === true) {
      const { element, top } = held.current;
      window.scrollBy(0, element.getBoundingClientRect().top - top);
    }
    held.current = null;
  }, [isReading]);

  // Docked, it hides the lower half: what takes the focus has to stay above it.
  useEffect(() => {
    if (!isReading || window.matchMedia("(min-width: 80rem)").matches) return undefined;
    const page = document.documentElement.style;
    page.scrollPaddingBottom = "calc(45svh + 12rem)";
    asked.current?.scrollIntoView({ block: "nearest" });
    return () => {
      page.scrollPaddingBottom = "12rem";
    };
  }, [isReading]);

  const hold = () => {
    const button = asked.current;
    // Scrolled on while reading: then it is the row in the middle that stays.
    const element =
      button !== null && isOnScreen(button)
        ? button
        : document
            .elementFromPoint(window.innerWidth / 4, window.innerHeight / 2)
            ?.closest("tr, p");
    held.current =
      element === null || element === undefined
        ? null
        : { element, top: element.getBoundingClientRect().top };
  };
  const show: Reader["show"] = (id, from, button, { itemId, quote, others = [] } = {}) => {
    asked.current = button;
    const update = () => {
      setOrigin(from);
      if (itemId !== undefined) setCiteFor(itemId);
      setRequest({ id, times: (request?.times ?? 0) + 1, quote, others });
    };
    // Choosing a clause goes on in the Policy, so the keyboard goes there too.
    const focusNext = () => {
      const cite = document.querySelector<HTMLElement>('[data-cite][tabindex="0"]');
      (itemId !== undefined && cite !== null ? cite : button).focus({ preventScroll: true });
    };
    if (isReading) {
      flushSync(update);
      if (itemId !== undefined) focusNext();
      return;
    }
    hold();
    change(update, focusNext);
  };
  const close = () => {
    hold();
    change(() => {
      setRequest(null);
    });
    if (asked.current !== null && isOnScreen(asked.current)) {
      asked.current.focus({ preventScroll: true });
    }
  };
  // The edit that asked; else the only one open.
  const open = Object.keys(sim.drafts);
  const target =
    citeFor !== null && open.includes(citeFor) ? citeFor : open.length === 1 ? open[0] : undefined;
  const draft = target === undefined ? undefined : sim.drafts[target];
  const citing: Citing | null =
    target === undefined || draft === undefined
      ? null
      : {
          name: sim.items.find((i) => i.id === target)?.description ?? "",
          ids: draft.clauses,
          quotes: draft.quotes,
          onToggle: (id) => {
            sim.setDraft(target, {
              ...draft,
              clauses: toggled(draft.clauses, id),
              quotes: withQuotes(draft.quotes, [{ id, quote: null }]),
            });
          },
          onQuote: (picked) => {
            sim.setDraft(target, {
              ...draft,
              clauses: [...new Set([...draft.clauses, ...picked.map((p) => p.id)])],
              quotes: withQuotes(draft.quotes, picked),
            });
          },
        };
  return (
    <PolicyReaderContext value={{ cited: request?.id ?? null, origin, show }}>
      <div className={cn(isReading && BESIDE)}>
        <div className="min-w-0">{children(isReading)}</div>
        {request !== null && (
          <PolicyReader
            cited={request.id}
            times={request.times}
            quote={request.quote}
            others={request.others}
            citing={citing}
            onClose={close}
          />
        )}
      </div>
    </PolicyReaderContext>
  );
}

function PolicyReader({
  cited,
  times,
  quote,
  others,
  citing,
  onClose,
}: {
  cited: string;
  times: number;
  quote: string | undefined;
  others: string[];
  citing: Citing | null;
  onClose: () => void;
}) {
  const [stop, setStop] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const scrollTo = (id: string) => {
    const box = ref.current;
    const target = box?.querySelector<HTMLElement>(`[data-clause="${id}"]`);
    if (box && target) box.scrollTop = target.offsetTop - 48;
  };
  useEffect(() => {
    scrollTo(cited);
    setStop(null);
  }, [cited, times]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      // Before the page's own Escape, which leaves the Claim.
      e.stopImmediatePropagation();
      onClose();
    };
    window.addEventListener("keydown", onKey, { capture: true });
    return () => {
      window.removeEventListener("keydown", onKey, { capture: true });
    };
  });
  // One Tab stop among some 400 "Cite" buttons; the arrow keys go from clause to clause.
  const isStopKnown = POLICY.some((c) => c.id === (stop ?? cited) && canCite(c));
  const tabStop = isStopKnown ? (stop ?? cited) : POLICY.find(canCite)?.id;
  const isCited = (own: string) => own === cited || own.startsWith(`${cited}.`);
  return (
    <aside
      aria-label="The Policy"
      className="z-30 flex flex-col rounded-lg border bg-background max-xl:fixed max-xl:inset-x-2 max-xl:bottom-28 max-xl:h-[45svh] max-xl:shadow-xl xl:sticky xl:top-4 xl:h-[calc(100svh-9.5rem)] xl:self-start"
    >
      <div className="flex flex-col gap-2 border-b p-3 text-sm">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="font-semibold">The Policy</h2>
            <p className="text-xs text-muted-foreground">{POLICY_EDITION}</p>
          </div>
          <Button size="icon-xs" variant="ghost" aria-label="Close the Policy" onClick={onClose}>
            <X aria-hidden />
          </Button>
        </div>
        {/* Always there, so a screen reader hears where it went. */}
        <output className="text-xs">
          {[...trail(cited), clause(cited)]
            .filter((c) => c !== undefined)
            .map(
              (c) => `${c.label} ${c.text.length > 32 ? `${c.text.slice(0, 32).trim()}…` : c.text}`,
            )
            .join(" › ")}
        </output>
        <div className="flex gap-2">
          <NativeSelect
            size="sm"
            aria-label="Go to an article"
            className="w-full"
            value=""
            onChange={(e) => {
              scrollTo(e.target.value);
              const from = POLICY.findIndex((c) => c.id === e.target.value);
              setStop(POLICY.slice(from).find(canCite)?.id ?? null);
            }}
          >
            <NativeSelectOption value="">Go to…</NativeSelectOption>
            {ARTICLES.map((c) => (
              <NativeSelectOption key={c.id} value={c.id ?? ""}>
                {c.label} {c.text}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              scrollTo(cited);
            }}
          >
            Back to {cited}
          </Button>
        </div>
        {citing !== null && (
          <p className="rounded-md bg-blue-600/10 px-2 py-1.5 text-xs">
            Drag over the words to cite, or choose “Cite” beside a clause. For your edit of{" "}
            <strong className="font-medium">{citing.name}</strong>.
            <span className="sr-only"> On “Cite”, the up and down arrows go to other clauses.</span>
          </p>
        )}
      </div>
      <div
        ref={ref}
        tabIndex={0}
        onKeyDown={(e) => {
          const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
          const from = e.target instanceof Element ? e.target.closest("[data-cite]") : null;
          if (step === undefined || from === null) return;
          e.preventDefault();
          const all = [...e.currentTarget.querySelectorAll<HTMLElement>("[data-cite]")];
          const next = all[all.indexOf(from as HTMLElement) + step];
          next?.focus();
          setStop(next?.dataset["cite"] ?? stop);
        }}
        role="region"
        aria-label="Policy text"
        className="relative flex-1 overflow-y-auto p-3 text-sm leading-relaxed"
      >
        {POLICY.map((c, i) => (
          <p
            key={c.id ?? `text-${i}`}
            data-clause={c.id ?? undefined}
            style={{ paddingLeft: `${Math.max(0, c.level - 1) * 0.75 + 0.4}rem` }}
            className={cn(
              "py-0.5",
              citing !== null && "group flex items-start justify-between gap-2 hover:bg-muted",
              c.level < 2 && c.id !== null && "pt-3 font-semibold",
              isCited(c.id ?? c.under ?? "") && "bg-yellow-200/70 dark:bg-yellow-800/60",
              // The item's own sub-clause, within a longer list that it cites.
              c.id !== null &&
                c.id !== cited &&
                others.includes(c.id) &&
                "bg-yellow-300 font-medium dark:bg-yellow-700",
            )}
          >
            <span>
              {c.label}{" "}
              <span data-words={c.level > 0 ? (c.id ?? c.under) : undefined}>
                <Marked
                  text={c.text}
                  quote={
                    citing?.quotes[c.id ?? c.under ?? ""] ??
                    ((c.id ?? c.under) === cited ? quote : undefined)
                  }
                />
              </span>
            </span>
            {citing !== null && c.id !== null && canCite(c) && (
              <CiteButton
                id={c.id}
                citing={citing}
                isOffered={c.id === cited}
                isStop={c.id === tabStop}
              />
            )}
          </p>
        ))}
        {citing !== null && <CiteSelection box={ref} onCite={citing.onQuote} />}
      </div>
    </aside>
  );
}

const canCite = (c: (typeof POLICY)[number]) => c.id !== null && c.level > 0;

export function toggled(ids: string[], id: string): string[] {
  return ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id];
}

// Shown on the clause under the pointer or the keyboard; always on touch, and once cited.
function CiteButton({
  id,
  citing,
  isOffered,
  isStop,
}: {
  id: string;
  citing: Citing;
  isOffered: boolean;
  isStop: boolean;
}) {
  const isOn = citing.ids.includes(id);
  return (
    <Button
      size="xs"
      variant={isOn ? "default" : "outline"}
      aria-pressed={isOn}
      data-cite={id}
      tabIndex={isStop ? 0 : -1}
      aria-label={`Cite ${id}`}
      className={cn(
        "shrink-0 font-normal select-none",
        !isOn &&
          !isOffered &&
          "opacity-0 group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100",
      )}
      onClick={() => {
        citing.onToggle(id);
      }}
    >
      {isOn ? "Cited" : "Cite"}
    </Button>
  );
}

function withQuotes(quotes: Record<string, string>, picked: Picked[]): Record<string, string> {
  const ids = new Set(picked.map((p) => p.id));
  return Object.fromEntries([
    ...Object.entries(quotes).filter(([id]) => !ids.has(id)),
    ...picked.flatMap((p) => (p.quote === null ? [] : [[p.id, p.quote] as const])),
  ]);
}

// The clause's text with the cited words marked.
export function Marked({ text, quote }: { text: string; quote: string | undefined }) {
  const start = quote === undefined ? -1 : text.indexOf(quote);
  if (quote === undefined || start < 0) return text;
  return (
    <>
      {text.slice(0, start)}
      <mark className="bg-yellow-300 text-foreground dark:bg-yellow-700">{quote}</mark>
      {text.slice(start + quote.length)}
    </>
  );
}

// What is selected in the box, clause by clause, in whole words.
function pickedIn(box: HTMLElement, range: Range): Picked[] {
  const picked: Picked[] = [];
  for (const words of box.querySelectorAll<HTMLElement>("[data-words]")) {
    const id = words.dataset["words"];
    if (id === undefined || !range.intersectsNode(words)) continue;
    const text = words.textContent;
    const offset = (node: Node, at: number) => {
      const before = document.createRange();
      before.selectNodeContents(words);
      before.setEnd(node, at);
      return before.toString().length;
    };
    let from = words.contains(range.startContainer)
      ? offset(range.startContainer, range.startOffset)
      : 0;
    let to = words.contains(range.endContainer)
      ? offset(range.endContainer, range.endOffset)
      : text.length;
    if (text.slice(from, to).trim() === "") continue;
    while (/\s/u.test(text.charAt(from))) from += 1;
    while (/\s/u.test(text.charAt(to - 1))) to -= 1;
    while (from > 0 && /\S/u.test(text.charAt(from - 1))) from -= 1;
    while (to < text.length && /\S/u.test(text.charAt(to))) to += 1;
    const isWhole = from === 0 && to === text.length;
    // A clause's further paragraphs carry its id too: the first one touched counts.
    if (!picked.some((p) => p.id === id)) {
      picked.push({ id, quote: isWhole ? null : text.slice(from, to) });
    }
  }
  return picked;
}

// Appears at the end of a selection. The keyboard has the "Cite" beside each clause instead.
function CiteSelection({
  box,
  onCite,
}: {
  box: RefObject<HTMLDivElement | null>;
  onCite: (picked: Picked[]) => void;
}) {
  const [offer, setOffer] = useState<{ picked: Picked[]; top: number; left: number } | null>(null);
  useEffect(() => {
    let isDragging = false;
    const read = () => {
      const selection = document.getSelection();
      const inside = box.current;
      if (inside === null || selection === null || selection.isCollapsed) {
        setOffer(null);
        return;
      }
      const range = selection.getRangeAt(0);
      const picked = inside.contains(range.commonAncestorContainer) ? pickedIn(inside, range) : [];
      const last = [...range.getClientRects()].at(-1);
      if (picked.length === 0 || last === undefined) {
        setOffer(null);
        return;
      }
      const around = inside.getBoundingClientRect();
      const below = last.bottom + 40 < around.bottom ? last.bottom + 4 : last.top - 32;
      setOffer({
        picked,
        top: below - around.top + inside.scrollTop,
        left: Math.max(8, Math.min(last.right - around.left - 60, around.width - 150)),
      });
    };
    const onDown = () => {
      isDragging = true;
    };
    const onUp = () => {
      isDragging = false;
      // A click clears the selection only after this event.
      requestAnimationFrame(read);
    };
    const onChange = () => {
      if (!isDragging) read();
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("pointerup", onUp);
    document.addEventListener("pointercancel", onUp);
    document.addEventListener("selectionchange", onChange);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("pointerup", onUp);
      document.removeEventListener("pointercancel", onUp);
      document.removeEventListener("selectionchange", onChange);
    };
  }, [box]);
  if (offer === null) return null;
  const [first] = offer.picked;
  return (
    <Button
      size="xs"
      className="absolute z-10 shadow-md select-none"
      style={{ top: offer.top, left: offer.left }}
      // Pressing it must not clear the selection first.
      onMouseDown={(e) => {
        e.preventDefault();
      }}
      onClick={() => {
        onCite(offer.picked);
        document.getSelection()?.removeAllRanges();
        setOffer(null);
      }}
    >
      {offer.picked.length === 1
        ? `Cite from ${first?.id ?? ""}`
        : `Cite ${offer.picked.length} clauses`}
    </Button>
  );
}
