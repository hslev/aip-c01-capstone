/* oxlint-disable max-lines-per-function -- throwaway prototype (#85), never merged */
// PROTOTYPE (#79, #85), throwaway: branch prototype/app-theme-palette only.
// The Dev Panel in its decided shape (#79 side sheet + stacked sections +
// badge button; bottom-right per #82's ADR proposal), now hosting the Appearance tool. The bottom
// bar cycles the palette candidate and the colour scheme (also ← / →) and
// reads out <html>'s theme state and CSP violations.
import { cn } from "cn";
import { ChevronDown, ChevronLeft, ChevronRight, Wrench, X } from "lucide-react";
import { Accordion, Dialog } from "radix-ui";
import { type ComponentProps, useEffect, useState } from "react";

import { appMetadata } from "@/shared/config";

import { useAppearance } from "./prototype-appearance";
import { type Palette, paletteInfo, palettes, schemeLabels, schemes } from "./prototype-search";
import { usePrototypeTools } from "./prototype-tools";

function CollapsedButton({ className, ...props }: ComponentProps<"button">) {
  return (
    <button
      type="button"
      aria-label="Open Dev Panel"
      className={cn(
        "flex h-9 items-center gap-2 rounded-full bg-primary py-1 pr-3 pl-2.5 text-xs text-primary-foreground shadow-lg transition-all outline-none hover:bg-primary/90 focus-visible:ring-[3px] focus-visible:ring-ring/50 active:scale-95",
        className,
      )}
      {...props}
    >
      <Wrench className="size-4" aria-hidden />
      <span className="rounded bg-amber-400 px-1.5 py-0.5 font-semibold text-amber-950 uppercase">
        local
      </span>
      <span className="font-mono">v{appMetadata.version}</span>
    </button>
  );
}

function useCspViolations() {
  const [violations, setViolations] = useState<string[]>([]);
  useEffect(() => {
    function onViolation(event: SecurityPolicyViolationEvent) {
      setViolations((prev) => [...prev, `${event.effectiveDirective} ${event.blockedURI}`]);
    }
    document.addEventListener("securitypolicyviolation", onViolation);
    return () => document.removeEventListener("securitypolicyviolation", onViolation);
  }, []);
  return violations;
}

function cycle<T>(values: readonly T[], current: T, step: 1 | -1): T {
  const index = values.indexOf(current);
  return values[(index + step + values.length) % values.length] ?? current;
}

function Axis<T extends string>({
  values,
  current,
  label,
  onChange,
}: {
  values: readonly T[];
  current: T;
  label: string;
  onChange: (value: T) => void;
}) {
  return (
    <div className="flex items-center gap-1">
      <button
        type="button"
        aria-label="previous"
        className="rounded-full p-1 hover:bg-white/15"
        onClick={() => onChange(cycle(values, current, -1))}
      >
        <ChevronLeft className="size-4" />
      </button>
      <span className="min-w-36 text-center">{label}</span>
      <button
        type="button"
        aria-label="next"
        className="rounded-full p-1 hover:bg-white/15"
        onClick={() => onChange(cycle(values, current, 1))}
      >
        <ChevronRight className="size-4" />
      </button>
    </div>
  );
}

export function PrototypeDevPanel() {
  const appearance = useAppearance();
  const { tools } = usePrototypeTools(appearance);
  const [open, setOpen] = useState(false);
  const violations = useCspViolations();

  // ← / → cycle the palette, except while typing or inside the panel.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest("input, textarea, [contenteditable], [role=dialog]")) return;
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      appearance.setPalette(
        cycle<Palette>(palettes, appearance.palette, event.key === "ArrowRight" ? 1 : -1),
      );
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <>
      <Dialog.Root open={open} onOpenChange={setOpen} modal={false}>
        <div className="fixed right-4 bottom-4 z-40">
          <Dialog.Trigger asChild>
            <CollapsedButton />
          </Dialog.Trigger>
        </div>
        <Dialog.Portal>
          <div
            data-state={open ? "open" : "closed"}
            aria-hidden
            className="fixed inset-0 z-50 bg-black/30 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0"
          />
          <Dialog.Content className="fixed inset-y-0 right-0 z-50 flex w-[30rem] max-w-[90vw] flex-col border-l bg-background text-foreground shadow-xl ease-in-out data-[state=closed]:animate-out data-[state=closed]:duration-300 data-[state=closed]:slide-out-to-right data-[state=open]:animate-in data-[state=open]:duration-500 data-[state=open]:slide-in-from-right">
            <div className="flex items-center gap-2 border-b px-4 py-2.5">
              <Wrench className="size-4" aria-hidden />
              <Dialog.Title className="flex-1 text-sm font-semibold">Dev Panel</Dialog.Title>
              <Dialog.Close
                className="rounded-sm p-1 opacity-70 hover:bg-accent hover:opacity-100"
                aria-label="Close Dev Panel"
              >
                <X className="size-4" />
              </Dialog.Close>
            </div>
            <Dialog.Description className="sr-only">
              Developer tools for this build
            </Dialog.Description>
            <div className="min-h-0 flex-1 overflow-y-auto">
              <Accordion.Root type="multiple" defaultValue={["appearance"]} className="divide-y">
                {tools.map((tool) => (
                  <Accordion.Item key={tool.id} value={tool.id}>
                    <Accordion.Header>
                      <Accordion.Trigger className="flex w-full items-center gap-2 px-4 py-2.5 text-sm font-medium hover:bg-accent [&[data-state=open]>svg:last-child]:rotate-180">
                        <tool.icon className="size-4" />
                        <span className="flex-1 text-left">{tool.title}</span>
                        <ChevronDown className="size-4 transition-transform duration-200" />
                      </Accordion.Trigger>
                    </Accordion.Header>
                    <Accordion.Content className="overflow-hidden data-[state=closed]:animate-accordion-up data-[state=open]:animate-accordion-down">
                      <div className="px-4 pb-3">{tool.render()}</div>
                    </Accordion.Content>
                  </Accordion.Item>
                ))}
              </Accordion.Root>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <div className="fixed bottom-4 left-1/2 z-[60] flex -translate-x-1/2 flex-col items-center gap-1 rounded-2xl bg-zinc-900 px-4 py-2 font-[system-ui] text-xs text-white shadow-2xl ring-2 ring-fuchsia-500">
        <div className="flex items-center gap-3">
          <span className="font-semibold text-fuchsia-300">PROTOTYPE</span>
          <Axis
            values={palettes}
            current={appearance.palette}
            label={paletteInfo[appearance.palette].label}
            onChange={appearance.setPalette}
          />
          <Axis
            values={schemes}
            current={appearance.scheme}
            label={schemeLabels[appearance.scheme]}
            onChange={appearance.setScheme}
          />
        </div>
        <div className="font-mono text-[11px] text-zinc-300">
          html[data-palette={appearance.palette}] · scheme={appearance.scheme}→{appearance.resolved}{" "}
          · edits={appearance.editCount} ·{" "}
          <span className={violations.length > 0 ? "font-bold text-red-400" : "text-emerald-400"}>
            CSP violations={violations.length}
          </span>
          {violations.length > 0 && <span className="text-red-300"> ({violations.at(-1)})</span>}
        </div>
      </div>
    </>
  );
}
