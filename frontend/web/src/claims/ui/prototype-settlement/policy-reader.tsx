// PROTOTYPE (throwaway): the whole Policy beside the sheet, opened on request at a cited
// clause, to see where it stands and what is around it.
import { cn } from "cn";
import { X } from "lucide-react";
import {
  createContext,
  type ReactNode,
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

type Reader = {
  // The clause on show, or null while the Policy is closed.
  cited: string | null;
  // Which place in the sheet asked last; stays after closing.
  origin: string | null;
  show: (id: string, origin: string, from: HTMLElement, citeFor?: string) => void;
};
// null where a page has no reader of this kind.
const PolicyReaderContext = createContext<Reader | null>(null);

// One place that cites clauses. A clause is read in one spot at a time: quoted here while the
// Policy is closed, in the Policy while it is open. Closing brings the quotations back, and
// with them the clause read last.
export function useQuotation() {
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
        reader.show(id, origin, from);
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
            reader.show(id, origin, from, itemId);
          },
    // For the quotation itself.
    quotation: {
      "data-quotation": origin,
      onShow:
        reader === null || quoted === null
          ? undefined
          : () => {
              if (button.current !== null) reader.show(quoted, origin, button.current);
            },
    },
  };
}

// Fades from one layout to the other, instead of a jump.
function change(update: () => void) {
  const isCalm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (isCalm || !("startViewTransition" in document)) {
    update();
    return;
  }
  document.startViewTransition(() => {
    flushSync(update);
  });
}

function isOnScreen(element: HTMLElement): boolean {
  const { top, bottom } = element.getBoundingClientRect();
  return element.isConnected && bottom > 0 && top < window.innerHeight;
}

// Room for both: the page's margins first, then a tighter sheet. Below that, over the page.
const BESIDE =
  "xl:mx-[max(-11.5rem,calc((72rem-100vw)/2))] xl:grid xl:grid-cols-[minmax(0,1fr)_22rem] xl:gap-4";

// The open edit that clauses can be attached to from the Policy.
type Citing = { name: string; ids: string[]; onToggle: (id: string) => void };

export function WithPolicyReader({
  sim,
  children,
}: {
  sim: Sim;
  children: (isReading: boolean) => ReactNode;
}) {
  const [citeFor, setCiteFor] = useState<string | null>(null);
  // `times` tells a second request for the same clause from the first.
  const [request, setRequest] = useState<{ id: string; times: number } | null>(null);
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
  const show: Reader["show"] = (id, from, button, itemId) => {
    asked.current = button;
    const update = () => {
      setOrigin(from);
      if (itemId !== undefined) setCiteFor(itemId);
      setRequest({ id, times: (request?.times ?? 0) + 1 });
    };
    if (isReading) {
      update();
      return;
    }
    hold();
    change(update);
    button.focus({ preventScroll: true });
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
          onToggle: (id) => {
            sim.setDraft(target, { ...draft, clauses: toggled(draft.clauses, id) });
          },
        };
  return (
    <PolicyReaderContext value={{ cited: request?.id ?? null, origin, show }}>
      <div className={cn(isReading && BESIDE)}>
        <div className="min-w-0">{children(isReading)}</div>
        {request !== null && (
          <PolicyReader cited={request.id} times={request.times} citing={citing} onClose={close} />
        )}
      </div>
    </PolicyReaderContext>
  );
}

function PolicyReader({
  cited,
  times,
  citing,
  onClose,
}: {
  cited: string;
  times: number;
  citing: Citing | null;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const scrollTo = (id: string) => {
    const box = ref.current;
    const target = box?.querySelector<HTMLElement>(`[data-clause="${id}"]`);
    if (box && target) box.scrollTop = target.offsetTop - box.offsetTop - 48;
  };
  useEffect(() => {
    scrollTo(cited);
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
  const isCited = (own: string) => own === cited || own.startsWith(`${cited}.`);
  return (
    <aside
      aria-label="The Policy"
      className="z-30 flex flex-col rounded-lg border bg-background max-xl:fixed max-xl:top-2 max-xl:right-2 max-xl:bottom-28 max-xl:w-[min(24rem,calc(100vw-1rem))] max-xl:shadow-xl xl:sticky xl:top-4 xl:h-[calc(100svh-9.5rem)] xl:self-start"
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
            Choose “Cite” beside a clause to attach it to your edit of{" "}
            <strong className="font-medium">{citing.name}</strong>.
          </p>
        )}
      </div>
      <div
        ref={ref}
        tabIndex={0}
        role="region"
        aria-label="Policy text"
        className="flex-1 overflow-y-auto p-3 text-sm leading-relaxed"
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
            )}
          >
            <span>
              {c.label} {c.text}
            </span>
            {citing !== null && c.id !== null && c.level > 0 && (
              <CiteButton id={c.id} citing={citing} isOffered={c.id === cited} />
            )}
          </p>
        ))}
      </div>
    </aside>
  );
}

export function toggled(ids: string[], id: string): string[] {
  return ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id];
}

// Shown on the clause under the pointer or the keyboard; always on touch, and once cited.
function CiteButton({ id, citing, isOffered }: { id: string; citing: Citing; isOffered: boolean }) {
  const isOn = citing.ids.includes(id);
  return (
    <Button
      size="xs"
      variant={isOn ? "default" : "outline"}
      aria-pressed={isOn}
      aria-label={`Cite ${id}`}
      className={cn(
        "shrink-0 font-normal",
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
