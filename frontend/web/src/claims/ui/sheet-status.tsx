import { Button } from "@/shared/ui/button";

import type { ApiFailure } from "../hooks/use-claims";
import type { SheetSaving } from "../hooks/use-settlement";
import { failureText, WAKING_TEXT } from "./failure-text";

function savingFailureText(failure: ApiFailure): string {
  return failure.kind === "Conflict"
    ? "This sheet can't be changed right now. The Claim may have moved on in another tab."
    : failureText(failure);
}

function progressText({ isSaving, isWaiting }: SheetSaving): string {
  if (isWaiting) {
    return WAKING_TEXT;
  }
  return isSaving ? "Saving…" : "All changes saved";
}

// There is no button to save, so this says what became of the changes.
export function SheetStatus({ saving }: { saving: SheetSaving }) {
  const { failure, wasStale, retry } = saving;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      {failure !== null && (
        <>
          <p role="alert" className="text-destructive">
            <strong className="font-medium">Not saved.</strong> {savingFailureText(failure)}
          </p>
          <Button size="xs" variant="outline" onClick={retry}>
            Try again
          </Button>
        </>
      )}
      {/* Always there, so a screen reader announces each change of its text. */}
      <output className="text-muted-foreground">
        {wasStale &&
          "This sheet had changed since you opened it, for example in another tab. It now shows the latest version with your changes. "}
        {failure === null && progressText(saving)}
      </output>
    </div>
  );
}
