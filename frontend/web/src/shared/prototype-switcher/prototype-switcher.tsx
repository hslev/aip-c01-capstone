// PROTOTYPE (throwaway): floating variant switcher. ← / → cycle variants
// (not while typing). Hidden in production builds.
import { ChevronLeft, ChevronRight } from "lucide-react";
import { type ReactNode, useEffect } from "react";

type Props = {
  readonly variants: readonly { key: string; name: string }[];
  readonly current: string;
  readonly onChange: (key: string) => void;
  readonly children?: ReactNode;
};

export function PrototypeSwitcher({ variants, current, onChange, children }: Props) {
  const i = Math.max(
    0,
    variants.findIndex((v) => v.key === current),
  );
  const go = (d: number) => {
    const next = variants[(i + d + variants.length) % variants.length];
    if (next) onChange(next.key);
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target;
      if (
        t instanceof HTMLElement &&
        t.closest("input, textarea, select, [contenteditable], [role=tab]") !== null
      )
        return;
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "ArrowRight") go(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  if (import.meta.env.PROD) return null;
  const v = variants[i];
  return (
    <div
      data-prototype-switcher
      className="fixed bottom-3 left-1/2 z-[60] flex -translate-x-1/2 items-center gap-3 rounded-full bg-neutral-950 px-3 py-1.5 font-sans text-xs text-white shadow-2xl ring-2 ring-fuchsia-500"
    >
      <span className="font-bold text-fuchsia-400">PROTOTYPE</span>
      <button type="button" aria-label="Previous variant" onClick={() => go(-1)}>
        <ChevronLeft className="size-4" />
      </button>
      <span className="min-w-40 text-center">
        {v?.key} ({v?.name})
      </span>
      <button type="button" aria-label="Next variant" onClick={() => go(1)}>
        <ChevronRight className="size-4" />
      </button>
      {children}
    </div>
  );
}
