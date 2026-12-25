import type { ClaimId, ClaimSummary } from "../api/claims-api";
import { useKeys } from "./use-keys";

// The loaded Claims that await a Review, seen from the open one.
export type ReviewQueue = {
  readonly count: number;
  // From 1; null if the open Claim isn't one of them.
  readonly position: number | null;
  // Around the ends, and undefined if there is no other.
  readonly next: ClaimId | undefined;
  readonly previous: ClaimId | undefined;
};

export function reviewQueue(
  claims: readonly ClaimSummary[],
  openClaim: ClaimId | undefined,
): ReviewQueue {
  const awaiting = claims.filter(({ state }) => state === "awaiting_review");
  const others = awaiting.filter(({ id }) => id !== openClaim);
  // A Claim needn't await a Review itself to have some before and after it.
  const at = claims.findIndex(({ id }) => id === openClaim);
  const after = claims.slice(at + 1).find((claim) => others.includes(claim));
  const before = claims.slice(0, Math.max(at, 0)).findLast((claim) => others.includes(claim));
  const position = awaiting.findIndex(({ id }) => id === openClaim) + 1;
  return {
    count: awaiting.length,
    position: position === 0 ? null : position,
    next: (after ?? others[0])?.id,
    previous: (before ?? others.at(-1))?.id,
  };
}

// j and k go to the next and the previous Claim, Escape back to the list. `areOn` is
// about the two letters only. `onLeave` is null on the list itself.
export function useReviewKeys(
  { next, previous }: ReviewQueue,
  {
    areOn,
    onOpen,
    onLeave,
  }: {
    areOn: boolean;
    onOpen: (id: ClaimId | undefined) => void;
    onLeave: (() => void) | null;
  },
): void {
  useKeys({
    ...(areOn && {
      j: () => {
        onOpen(next);
      },
      k: () => {
        onOpen(previous);
      },
    }),
    ...(onLeave !== null && { Escape: onLeave }),
  });
}
