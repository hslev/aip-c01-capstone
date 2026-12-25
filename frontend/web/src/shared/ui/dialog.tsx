import { X } from "lucide-react";
import { type ReactNode, useId, useLayoutEffect, useRef } from "react";

import { Button } from "./button";

// A modal dialog on the browser's own <dialog>, not shadcn's: Radix locks the
// page's scrolling with an inline <style>, which the CSP blocks. `showModal`
// needs none, and it makes the rest of the page inert and handles Escape.
//
// Render it while it should be open. `onClose` asks the caller to stop.
export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  // A layout effect, so `close` runs while the element is still in the page:
  // only then does the browser give focus back to what opened the dialog.
  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => {
      dialog?.close();
    };
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      className="m-auto w-full max-w-md rounded-lg border bg-background p-6 text-foreground shadow-lg backdrop:bg-black/50"
      onClose={(event) => {
        // StrictMode closes and reopens it once; that is not the user closing it.
        if (!event.currentTarget.open) {
          onClose();
        }
      }}
    >
      <div className="mb-4 flex items-center justify-between gap-4">
        <h2 id={titleId} className="text-lg font-semibold">
          {title}
        </h2>
        <Button variant="ghost" size="icon-sm" aria-label="Close" onClick={onClose}>
          <X aria-hidden />
        </Button>
      </div>
      {children}
    </dialog>
  );
}
