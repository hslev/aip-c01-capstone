import { useEffect } from "react";

// Where a key already means something else: writing, or closing what is on top.
const TAKEN = "input, select, textarea, [contenteditable], dialog, [role=dialog]";
const OPEN_DIALOG = "dialog[open], [role=dialog]";

function isTaken(event: KeyboardEvent): boolean {
  return (
    event.defaultPrevented ||
    event.ctrlKey ||
    event.metaKey ||
    event.altKey ||
    (event.target instanceof Element && event.target.closest(TAKEN) !== null) ||
    document.querySelector(OPEN_DIALOG) !== null
  );
}

// Single keys for the whole page, by `KeyboardEvent.key`.
export function useKeys(actions: Readonly<Partial<Record<string, () => void>>>): void {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const action = actions[event.key];
      if (action !== undefined && !isTaken(event)) {
        event.preventDefault();
        action();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [actions]);
}
