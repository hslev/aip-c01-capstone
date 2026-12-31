import { Button } from "@/shared/ui/button";

import { takeFocus } from "./sheet-field";

// What just happened, and the way back.
export function UndoNotice({
  text,
  onUndo,
  takesFocus = false,
}: {
  text: string;
  onUndo: () => void;
  // Where the button that had the focus is gone.
  takesFocus?: boolean;
}) {
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
      <output>{text}</output>
      <Button
        ref={takesFocus ? takeFocus : undefined}
        size="xs"
        variant="outline"
        aria-label={`Undo: ${text}`}
        onClick={onUndo}
      >
        Undo
      </Button>
    </p>
  );
}
