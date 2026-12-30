// PROTOTYPE (throwaway): the whole Policy beside the sheet, opened on request at a cited
// clause, to see where it stands and what is around it.
import { cn } from "cn";
import { X } from "lucide-react";
import { createContext, type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";
import { NativeSelect, NativeSelectOption } from "@/shared/ui/native-select";

import { ARTICLES, clause, POLICY, POLICY_EDITION, trail } from "./policy";

type Reader = { cited: string | null; show: (id: string, from: HTMLElement) => void };
// null where a page has no reader of this kind.
export const PolicyReaderContext = createContext<Reader | null>(null);

// Room for both: the page's margins first, then a tighter sheet. Below that, over the page.
const BESIDE =
  "xl:mx-[max(-11.5rem,calc((72rem-100vw)/2))] xl:grid xl:grid-cols-[minmax(0,1fr)_22rem] xl:gap-4";

export function WithPolicyReader({ children }: { children: (isReading: boolean) => ReactNode }) {
  // `times` tells a second request for the same clause from the first.
  const [request, setRequest] = useState<{ id: string; times: number } | null>(null);
  const from = useRef<{ element: HTMLElement; top: number } | null>(null);
  const isReading = request !== null;

  // The sheet changes its width; what was clicked stays where it was on the screen.
  useLayoutEffect(() => {
    const origin = from.current;
    if (origin?.element.isConnected === true) {
      window.scrollBy(0, origin.element.getBoundingClientRect().top - origin.top);
    }
  }, [isReading]);

  const hold = (element: HTMLElement) => {
    from.current = { element, top: element.getBoundingClientRect().top };
  };
  const close = () => {
    if (from.current?.element.isConnected === true) {
      hold(from.current.element);
      from.current.element.focus({ preventScroll: true });
    }
    setRequest(null);
  };
  return (
    <PolicyReaderContext
      value={{
        cited: request?.id ?? null,
        show: (id, element) => {
          hold(element);
          setRequest({ id, times: (request?.times ?? 0) + 1 });
        },
      }}
    >
      <div className={cn(isReading && BESIDE)}>
        <div className="min-w-0">{children(isReading)}</div>
        {request !== null && (
          <PolicyReader cited={request.id} times={request.times} onClose={close} />
        )}
      </div>
    </PolicyReaderContext>
  );
}

function PolicyReader({
  cited,
  times,
  onClose,
}: {
  cited: string;
  times: number;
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
              c.level < 2 && c.id !== null && "pt-3 font-semibold",
              isCited(c.id ?? c.under ?? "") && "bg-yellow-200/70 dark:bg-yellow-800/60",
            )}
          >
            {c.label} {c.text}
          </p>
        ))}
      </div>
    </aside>
  );
}
