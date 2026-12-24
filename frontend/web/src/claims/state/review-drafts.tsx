import {
  createContext,
  type Dispatch,
  type ReactNode,
  useContext,
  useEffect,
  useReducer,
} from "react";

import type { ClaimId, FieldDecision, FieldKey, ReviewDecisions } from "../api/claims-api";

type Drafts = ReadonlyMap<ClaimId, ReviewDecisions>;

type Change =
  | { readonly kind: "decide"; readonly id: ClaimId; readonly changes: ReviewDecisions }
  | { readonly kind: "discard"; readonly id: ClaimId };

const NO_DECISIONS: ReviewDecisions = {};

function changeDrafts(drafts: Drafts, change: Change): Drafts {
  switch (change.kind) {
    case "decide":
      return new Map(drafts).set(change.id, { ...drafts.get(change.id), ...change.changes });
    case "discard":
      return new Map([...drafts].filter(([id]) => id !== change.id));
    default:
      return change satisfies never;
  }
}

const ReviewDraftsContext = createContext<readonly [Drafts, Dispatch<Change>] | null>(null);

function countDecisions(decisions: ReviewDecisions): number {
  return Object.values(decisions).filter((decision) => decision !== undefined).length;
}

// The Reviews an Adjuster has begun and not submitted. They exist in this tab only:
// the server knows a Review once it is complete. TanStack Query holds what the server
// said, so what the server hasn't heard yet needs a place of its own.
export function ReviewDraftsProvider({ children }: { children: ReactNode }) {
  const store = useReducer(changeDrafts, new Map<ClaimId, ReviewDecisions>());
  const [drafts] = store;
  const hasWork = [...drafts.values()].some((decisions) => countDecisions(decisions) > 0);

  // Closing or reloading the tab would lose them, so the browser asks first.
  useEffect(() => {
    if (!hasWork) {
      return undefined;
    }
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    globalThis.addEventListener("beforeunload", warn);
    return () => {
      globalThis.removeEventListener("beforeunload", warn);
    };
  }, [hasWork]);

  return <ReviewDraftsContext value={store}>{children}</ReviewDraftsContext>;
}

function useReviewDrafts() {
  const store = useContext(ReviewDraftsContext);
  if (store === null) {
    throw new Error("review drafts need their provider above them");
  }
  return store;
}

// How many fields of a Claim are decided, for the Claims whose Review has begun.
export function useReviewProgress(): (id: ClaimId) => number {
  const [drafts] = useReviewDrafts();
  return (id) => countDecisions(drafts.get(id) ?? NO_DECISIONS);
}

// The unsubmitted Review of one Claim.
export function useReviewDraft(id: ClaimId) {
  const [drafts, dispatch] = useReviewDrafts();
  const decisions = drafts.get(id) ?? NO_DECISIONS;
  return {
    decisions,
    decidedCount: countDecisions(decisions),
    // null takes the decision back.
    decide: (field: FieldKey, decision: FieldDecision | null) => {
      dispatch({ kind: "decide", id, changes: { [field]: decision ?? undefined } });
    },
    acceptAll: (fields: readonly FieldKey[]) => {
      const changes = Object.fromEntries(
        fields.map((field) => [field, { decision: "accept" } as const]),
      );
      dispatch({ kind: "decide", id, changes });
    },
    discard: () => {
      dispatch({ kind: "discard", id });
    },
  };
}
