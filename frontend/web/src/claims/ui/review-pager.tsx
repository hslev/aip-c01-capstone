import { ChevronLeft, ChevronRight, type LucideIcon } from "lucide-react";

import { Button } from "@/shared/ui/button";

import type { ClaimId } from "../hooks/use-claims";
import type { ReviewKeysSetting } from "../hooks/use-review-keys-setting";
import type { ReviewQueue } from "../hooks/use-review-queue";

function Step({
  name,
  shortcut,
  icon: Icon,
  to,
  onOpen,
}: {
  name: string;
  // null while the keys are off: the name must not promise one that does nothing.
  shortcut: string | null;
  icon: LucideIcon;
  to: ClaimId | undefined;
  onOpen: (id: ClaimId | undefined) => void;
}) {
  const label = shortcut === null ? name : `${name} (${shortcut})`;
  return (
    <Button
      size="icon-xs"
      variant="outline"
      aria-label={label}
      title={label}
      aria-keyshortcuts={shortcut ?? undefined}
      disabled={to === undefined}
      onClick={() => {
        onOpen(to);
      }}
    >
      <Icon aria-hidden />
    </Button>
  );
}

// From one Claim that awaits a Review to the next. The names tell the keys.
export function ReviewPager({
  queue: { count, position, next, previous },
  keys,
  onOpen,
}: {
  queue: ReviewQueue;
  keys: ReviewKeysSetting;
  onOpen: (id: ClaimId | undefined) => void;
}) {
  if (count === 0) {
    return null;
  }
  return (
    <nav aria-label="Claims awaiting review" className="flex items-center gap-2 text-sm">
      <Step
        name="Previous Claim"
        shortcut={keys.areOn ? "k" : null}
        icon={ChevronLeft}
        to={previous}
        onOpen={onOpen}
      />
      <span className="tabular-nums">
        {`${position === null ? "" : `${position} of `}${count} awaiting review`}
      </span>
      <Step
        name="Next Claim"
        shortcut={keys.areOn ? "j" : null}
        icon={ChevronRight}
        to={next}
        onOpen={onOpen}
      />
      <Button size="xs" variant="ghost" onClick={keys.toggle}>
        {keys.areOn ? "Turn off keys j and k" : "Turn on keys j and k"}
      </Button>
    </nav>
  );
}
