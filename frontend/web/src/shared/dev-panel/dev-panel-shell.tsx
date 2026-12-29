import { cn } from "cn";
import { Wrench, X } from "lucide-react";
import { Dialog } from "radix-ui";
import { type ComponentProps, useState, useSyncExternalStore } from "react";

import { type AppConfig, appMetadata } from "@/shared/config";
import { buttonVariants } from "@/shared/ui/button";

import { DevPanelProvider } from "./dev-panel-context";
import { DevPanelSections } from "./dev-panel-sections";
import type { DevPanelButton, DevTool } from "./dev-tool";

// Loaded only through the gate's dynamic import(); never import it statically.

const UNLABELLED: NonNullable<DevTool["button"]> = {
  current: () => null,
  onChange: () => () => {},
};

// Reads the label and the classes one by one: they are strings, so a tool may return a
// new object each time without making React render for ever.
function useToolButton(tools: readonly DevTool[]): DevPanelButton | null {
  const { current, onChange } =
    tools.find(({ button }) => button !== undefined)?.button ?? UNLABELLED;
  const label = useSyncExternalStore(onChange, () => current()?.label);
  const className = useSyncExternalStore(onChange, () => current()?.className);
  if (label === undefined) {
    return null;
  }
  return className === undefined ? { label } : { label, className };
}

type OpenButtonProps = ComponentProps<"button"> & {
  environment: AppConfig["environment"];
  label: string | undefined;
};

// Spreads its props so `Dialog.Trigger asChild` can add onClick, aria-expanded,
// data-state and the ref. Never name a prop `style` here: Radix's Slot would
// merge it into an inline style attribute, which the CSP blocks.
function OpenButton({ environment, label, className, ...props }: OpenButtonProps) {
  return (
    <button
      type="button"
      className={cn(
        buttonVariants(),
        "rounded-full px-2.5 text-xs shadow-lg active:scale-95 has-[>svg]:px-2.5 sm:pr-3",
        className,
      )}
      {...props}
    >
      <Wrench className="size-4" aria-hidden />
      {/* Text, not aria-label, so the visible badge and label stay part of the name. */}
      <span className="sr-only">Open Dev Panel</span>
      <span className="hidden rounded bg-amber-400 px-1.5 py-0.5 font-semibold text-amber-950 uppercase sm:inline">
        {environment}
      </span>
      {label === undefined ? (
        <span className="hidden font-mono sm:inline">v{appMetadata.version}</span>
      ) : (
        <span>{label}</span>
      )}
    </button>
  );
}

// A plain div, because Dialog.Overlay renders only in modal mode. A click on it
// is an outside click, so it closes the sheet; Dialog.Portal mounts and
// unmounts it with the sheet, after its fade.
function SheetBackdrop({ open }: { open: boolean }) {
  return (
    <div
      aria-hidden
      data-state={open ? "open" : "closed"}
      className="fixed inset-0 z-50 bg-black/50 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0"
    />
  );
}

function Sheet({ tools }: { tools: readonly DevTool[] }) {
  return (
    <Dialog.Content className="fixed inset-y-0 right-0 z-50 flex h-full w-3/4 flex-col border-l bg-background text-foreground shadow-lg transition ease-in-out data-[state=closed]:animate-out data-[state=closed]:duration-300 data-[state=closed]:slide-out-to-right data-[state=open]:animate-in data-[state=open]:duration-500 data-[state=open]:slide-in-from-right sm:max-w-sm">
      <div className="flex items-center gap-2 border-b px-4 py-2.5">
        <Wrench className="size-4" aria-hidden />
        <Dialog.Title className="flex-1 text-sm font-semibold">Dev Panel</Dialog.Title>
        <Dialog.Close
          aria-label="Close Dev Panel"
          className={cn(
            buttonVariants({ variant: "ghost", size: "icon-xs" }),
            "opacity-70 hover:opacity-100",
          )}
        >
          <X className="size-4" aria-hidden />
        </Dialog.Close>
      </div>
      <Dialog.Description className="sr-only">Developer tools for this build</Dialog.Description>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <DevPanelSections tools={tools} />
      </div>
    </Dialog.Content>
  );
}

export type DevPanelShellProps = { config: AppConfig; tools: readonly DevTool[] };

// Non-modal on purpose: a modal Dialog's scroll lock injects an inline <style>,
// which the CSP blocks. Radix still moves focus into the sheet on open and back
// to the button on Escape or the close button; there is no focus trap.
// Each tool's Overlay mounts outside the Dialog, so it stays while the sheet is closed.
export function DevPanelShell({ config, tools }: DevPanelShellProps) {
  const [open, setOpen] = useState(false);
  const button = useToolButton(tools);
  return (
    <DevPanelProvider value={{ config }}>
      {tools.map(({ id, Overlay: ToolOverlay }) =>
        ToolOverlay === undefined ? null : <ToolOverlay key={id} />,
      )}
      <Dialog.Root open={open} onOpenChange={setOpen} modal={false}>
        <div className="fixed right-4 bottom-4 z-40">
          <Dialog.Trigger asChild>
            <OpenButton
              environment={config.environment}
              label={button?.label}
              className={button?.className}
            />
          </Dialog.Trigger>
        </div>
        <Dialog.Portal>
          <SheetBackdrop open={open} />
          <Sheet tools={tools} />
        </Dialog.Portal>
      </Dialog.Root>
    </DevPanelProvider>
  );
}
