/* oxlint-disable max-lines-per-function -- throwaway prototype (#79), never merged */
// PROTOTYPE (#79), throwaway: branch prototype/dev-panel-shape only, never main.
// Three shapes the collapsed button expands into (?variant=), three in-panel
// navigations (?nav=) and two collapsed buttons (?button=), mounted in the real
// app layout. Motion is shadcn's own: tw-animate-css classes keyed on Radix
// data-state, so Radix's Presence keeps a closing element mounted until its
// exit animation ends.
import { useNavigate, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import { ChevronDown, ChevronLeft, ChevronRight, Minus, Wrench, X } from "lucide-react";
import { Accordion, Collapsible, Dialog, Popover, Tabs } from "radix-ui";
import { type ComponentProps, type ReactNode, useEffect, useState } from "react";

import { appMetadata } from "@/shared/config";

import {
  type ButtonStyle,
  buttonLabels,
  buttons,
  type Nav,
  navLabels,
  navs,
  type Shape,
  shapeLabels,
  shapes,
} from "./prototype-search";
import { type PrototypeTool, usePrototypeTools } from "./prototype-tools";

// ---------------------------------------------------------------- navigation

function ToolNav({
  nav,
  tools,
  active,
  setActive,
}: {
  nav: Nav;
  tools: PrototypeTool[];
  active: string;
  setActive: (id: string) => void;
}) {
  if (nav === "sections") {
    return (
      <Accordion.Root type="multiple" defaultValue={[active]} className="divide-y">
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
    );
  }

  const vertical = nav === "list";
  return (
    <Tabs.Root
      value={active}
      onValueChange={setActive}
      orientation={vertical ? "vertical" : "horizontal"}
      className={cn("flex min-h-0 flex-1", vertical ? "flex-row" : "flex-col")}
    >
      <Tabs.List
        className={cn(
          "flex shrink-0",
          vertical ? "w-48 flex-col gap-0.5 border-r p-2" : "gap-1 border-b px-2 pt-2",
        )}
      >
        {tools.map((tool) => (
          <Tabs.Trigger
            key={tool.id}
            value={tool.id}
            className={cn(
              "flex items-center gap-2 text-sm text-muted-foreground transition-colors hover:text-foreground data-[state=active]:text-foreground",
              vertical
                ? "rounded-md px-2 py-1.5 data-[state=active]:bg-accent"
                : "-mb-px border-b-2 border-transparent px-2 pb-2 data-[state=active]:border-primary",
            )}
          >
            <tool.icon className="size-4" />
            {tool.title}
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      {tools.map((tool) => (
        <Tabs.Content
          key={tool.id}
          value={tool.id}
          className="min-h-0 flex-1 overflow-auto p-4 outline-none data-[state=active]:animate-in data-[state=active]:fade-in-0 data-[state=active]:slide-in-from-bottom-1"
        >
          {tool.render()}
        </Tabs.Content>
      ))}
    </Tabs.Root>
  );
}

// ------------------------------------------------------------ collapsed button

// React 19: `ref` is a plain prop, so Radix's asChild can attach to it.
function CollapsedButton({
  look,
  open,
  className,
  ...props
}: { look: ButtonStyle; open: boolean } & ComponentProps<"button">) {
  const Icon = open ? X : Wrench;
  return (
    <button
      type="button"
      aria-label={open ? "Close Dev Panel" : "Open Dev Panel"}
      className={cn(
        "flex items-center gap-2 rounded-full bg-primary text-primary-foreground shadow-lg transition-all outline-none hover:bg-primary/90 focus-visible:ring-[3px] focus-visible:ring-ring/50 active:scale-95",
        look === "icon" ? "size-11 justify-center" : "h-9 py-1 pr-3 pl-2.5 text-xs",
        className,
      )}
      {...props}
    >
      <Icon
        className={cn("size-4 transition-transform duration-200", open && "rotate-90")}
        aria-hidden
      />
      {look === "badge" && (
        <>
          <span className="rounded bg-amber-400 px-1.5 py-0.5 font-semibold text-amber-950 uppercase">
            local
          </span>
          <span className="font-mono">v{appMetadata.version}</span>
        </>
      )}
    </button>
  );
}

function PanelHeader({ children }: { children?: ReactNode }) {
  return (
    <div className="flex items-center gap-2 border-b px-4 py-2.5">
      <Wrench className="size-4" aria-hidden />
      <h2 className="flex-1 text-sm font-semibold">Dev Panel</h2>
      {children}
    </div>
  );
}

type ShapeProps = {
  open: boolean;
  setOpen: (open: boolean) => void;
  button: ButtonStyle;
  body: ReactNode;
};

// ----------------------------------------------------- A: anchored popover card
// Modal-feeling but non-modal: outside click or Escape dismisses it. Grows out
// of the button through Radix's computed transform origin.

function PopoverShape({ open, setOpen, button, body }: ShapeProps) {
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <div className="fixed right-4 bottom-4 z-50">
        <Popover.Trigger asChild>
          <CollapsedButton look={button} open={open} />
        </Popover.Trigger>
      </div>
      <Popover.Portal>
        <Popover.Content
          side="top"
          align="end"
          sideOffset={8}
          collisionPadding={16}
          className="z-50 flex h-[26rem] w-[30rem] origin-(--radix-popover-content-transform-origin) flex-col overflow-hidden rounded-lg border bg-popover text-popover-foreground shadow-xl outline-none data-[side=top]:slide-in-from-bottom-2 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95"
        >
          <PanelHeader />
          {body}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

// ------------------------------------------------------------ B: side sheet
// shadcn's Sheet: a modal Radix Dialog sliding in from the right with an overlay.
// Locks page scroll and focus while open.

// Non-modal: a modal Dialog's scroll lock injects an inline <style> that the
// CSP blocks. The overlay is a plain div (Dialog.Overlay renders only when
// modal); a click on it is an outside click, so it still closes the sheet.
function SheetShape({ open, setOpen, button, body }: ShapeProps) {
  return (
    <Dialog.Root open={open} onOpenChange={setOpen} modal={false}>
      <div className="fixed right-4 bottom-4 z-50">
        <Dialog.Trigger asChild>
          <CollapsedButton look={button} open={false} />
        </Dialog.Trigger>
      </div>
      <Dialog.Portal>
        <div
          data-state={open ? "open" : "closed"}
          aria-hidden
          className="fixed inset-0 z-50 bg-black/30 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0"
        />
        <Dialog.Content className="fixed inset-y-0 right-0 z-50 flex w-[28rem] max-w-[90vw] flex-col border-l bg-background shadow-xl ease-in-out data-[state=closed]:animate-out data-[state=closed]:duration-300 data-[state=closed]:slide-out-to-right data-[state=open]:animate-in data-[state=open]:duration-500 data-[state=open]:slide-in-from-right">
          <PanelHeader>
            <Dialog.Close
              className="rounded-sm p-1 opacity-70 hover:bg-accent hover:opacity-100"
              aria-label="Close Dev Panel"
            >
              <X className="size-4" />
            </Dialog.Close>
          </PanelHeader>
          <Dialog.Title className="sr-only">Dev Panel</Dialog.Title>
          <Dialog.Description className="sr-only">
            Developer tools for this build
          </Dialog.Description>
          {body}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

// --------------------------------------------------------- C: docked card
// Non-modal and pinned: it stays open while you click around the app, and only
// the minimise button closes it. Grows from the button's corner.

function DockedShape({ open, setOpen, button, body }: ShapeProps) {
  return (
    <Collapsible.Root
      open={open}
      onOpenChange={setOpen}
      className="fixed right-4 bottom-4 z-50 flex flex-col items-end gap-2"
    >
      <Collapsible.Content className="flex h-[28rem] w-[34rem] max-w-[calc(100vw-2rem)] origin-bottom-right flex-col overflow-hidden rounded-xl border bg-card text-card-foreground shadow-2xl duration-200 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-50 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-50">
        <PanelHeader>
          <Collapsible.Trigger
            className="rounded-sm p-1 opacity-70 hover:bg-accent hover:opacity-100"
            aria-label="Minimise Dev Panel"
          >
            <Minus className="size-4" />
          </Collapsible.Trigger>
        </PanelHeader>
        {body}
      </Collapsible.Content>
      {!open && (
        <Collapsible.Trigger asChild>
          <CollapsedButton
            look={button}
            open={false}
            className="animate-in duration-200 fade-in-0 zoom-in-75"
          />
        </Collapsible.Trigger>
      )}
    </Collapsible.Root>
  );
}

// ------------------------------------------------- switcher and state readout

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
  labels,
  onChange,
}: {
  values: readonly T[];
  current: T;
  labels: Record<T, string>;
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
      <span className="min-w-28 text-center">{labels[current]}</span>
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
  const search = useSearch({ from: "__root__" });
  const navigate = useNavigate();
  const shape: Shape = search.variant ?? "popover";
  const nav: Nav = search.nav ?? "tabs";
  const button: ButtonStyle = search.button ?? "icon";

  const [open, setOpen] = useState(false);
  const [active, setActive] = useState("info");
  const { tools, documentDerived } = usePrototypeTools();
  const violations = useCspViolations();

  function set(patch: { variant?: Shape; nav?: Nav; button?: ButtonStyle }) {
    void navigate({ to: ".", search: (prev) => ({ ...prev, ...patch }), replace: true });
  }

  // ← / → cycle the shape, except while typing.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest("input, textarea, [contenteditable]")) return;
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      // Radix tabs use arrows for roving focus; leave them alone inside the panel.
      if (target?.closest("[role=tablist]")) return;
      set({ variant: cycle(shapes, shape, event.key === "ArrowRight" ? 1 : -1) });
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const body = <ToolNav nav={nav} tools={tools} active={active} setActive={setActive} />;
  const props = { open, setOpen, button, body };

  return (
    <>
      {shape === "popover" && <PopoverShape {...props} />}
      {shape === "sheet" && <SheetShape {...props} />}
      {shape === "docked" && <DockedShape {...props} />}

      <div className="fixed bottom-4 left-1/2 z-[60] flex -translate-x-1/2 flex-col items-center gap-1 rounded-2xl bg-zinc-900 px-4 py-2 text-xs text-white shadow-2xl ring-2 ring-fuchsia-500">
        <div className="flex items-center gap-3">
          <span className="font-semibold text-fuchsia-300">PROTOTYPE</span>
          <Axis
            values={shapes}
            current={shape}
            labels={shapeLabels}
            onChange={(v) => set({ variant: v })}
          />
          <Axis values={navs} current={nav} labels={navLabels} onChange={(v) => set({ nav: v })} />
          <Axis
            values={buttons}
            current={button}
            labels={buttonLabels}
            onChange={(v) => set({ button: v })}
          />
        </div>
        <div className="font-mono text-[11px] text-zinc-300">
          open={String(open)} · tool={active} · guardrail.documentDerived=
          {documentDerived ? "on" : "off"} ·{" "}
          <span className={violations.length > 0 ? "font-bold text-red-400" : "text-emerald-400"}>
            CSP violations={violations.length}
          </span>
          {violations.length > 0 && <span className="text-red-300"> ({violations.at(-1)})</span>}
        </div>
      </div>
    </>
  );
}
