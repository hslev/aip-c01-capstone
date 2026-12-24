import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/shared/ui/button";

import type { ReviewQueue } from "../hooks/use-review-queue";
import type { ClaimId } from "../hooks/use-claims";

// From one Claim that awaits a Review to the next. The names tell the keys.
export function ReviewPager({
  queue: { count, position, next, previous },
  onOpen,
}: {
  queue: ReviewQueue;
  onOpen: (id: ClaimId | undefined) => void;
}) {
  if (count === 0) {
    return null;
  }
  return (
    <nav aria-label="Claims awaiting review" className="flex items-center gap-2 text-sm">
      <Button
        size="icon-xs"
        variant="outline"
        aria-label="Previous Claim (k)"
        title="Previous Claim (k)"
        aria-keyshortcuts="k"
        disabled={previous === undefined}
        onClick={() => {
          onOpen(previous);
        }}
      >
        <ChevronLeft aria-hidden />
      </Button>
      <span className="tabular-nums">
        {`${position === null ? "" : `${position} of `}${count} awaiting review`}
      </span>
      <Button
        size="icon-xs"
        variant="outline"
        aria-label="Next Claim (j)"
        title="Next Claim (j)"
        aria-keyshortcuts="j"
        disabled={next === undefined}
        onClick={() => {
          onOpen(next);
        }}
      >
        <ChevronRight aria-hidden />
      </Button>
    </nav>
  );
}
