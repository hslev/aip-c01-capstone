import { Link } from "@tanstack/react-router";
import { X } from "lucide-react";
import { useEffect, useEffectEvent, useState } from "react";

import { Button } from "@/shared/ui/button";

import type { ClaimSummary } from "../hooks/use-claims";

const SHOWN_MS = 8000;

export type ReviewMessage = { readonly claim: ClaimSummary; readonly hasNext: boolean };

type ToastProps = { message: ReviewMessage; onDismiss: () => void };

function messageText({ claim, hasNext }: ReviewMessage): string {
  const outcome = `${claim.claimNumber} is now Reviewed.`;
  return `${outcome} ${hasNext ? "This is the next Claim." : "No other Claim here awaits a Review."}`;
}

// It leaves by itself, but not from under a pointer or the keyboard.
function ToastActions({ message: { claim }, onDismiss }: ToastProps) {
  const [isHeld, setIsHeld] = useState(false);
  const leave = useEffectEvent(onDismiss);
  useEffect(() => {
    if (isHeld) {
      return undefined;
    }
    const timer = setTimeout(() => {
      leave();
    }, SHOWN_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [isHeld]);
  const hold = () => {
    setIsHeld(true);
  };
  const release = () => {
    setIsHeld(false);
  };
  return (
    <div
      className="flex shrink-0 items-center gap-2"
      onPointerEnter={hold}
      onPointerLeave={release}
      onFocus={hold}
      onBlur={release}
    >
      <Link
        to="/"
        search={{ open: claim.id }}
        aria-label={`View ${claim.claimNumber}`}
        className="underline underline-offset-4"
        onClick={onDismiss}
      >
        View
      </Link>
      <Button size="icon-xs" variant="ghost" aria-label="Dismiss" onClick={onDismiss}>
        <X aria-hidden />
      </Button>
    </div>
  );
}

// Tells of a submitted Review while the page moves on. Written by hand: sonner, the usual
// choice, puts a <style> into the page, which the CSP blocks.
export function ReviewToast({
  message,
  onDismiss,
}: {
  message: ReviewMessage | null;
  onDismiss: () => void;
}) {
  return (
    <div className="fixed top-4 right-4 z-50 flex max-w-sm items-center gap-3 rounded-lg border bg-background p-4 text-sm shadow-lg has-[output:empty]:sr-only">
      {/* Always there, so a screen reader announces each change of its text. */}
      <output>{message !== null && messageText(message)}</output>
      {message !== null && (
        <ToastActions key={message.claim.id} message={message} onDismiss={onDismiss} />
      )}
    </div>
  );
}
