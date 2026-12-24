import {
  createContext,
  type Dispatch,
  type ReactNode,
  useContext,
  useEffect,
  useReducer,
} from "react";

import type {
  ClaimDetail,
  ClaimId,
  FieldDecision,
  FieldKey,
  ReviewDecisions,
  ReviewSubmission,
} from "../api/claims-api";

// A Review as far as it has come. It belongs to the document it is about: once that is
// replaced, in this tab or elsewhere, the draft counts for nothing.
type Drafts = ReadonlyMap<ClaimId, ReviewSubmission>;

type Subject = Pick<ClaimDetail, "id" | "uploadId">;

type Change =
  | { readonly kind: "decide"; readonly about: Subject; readonly changes: ReviewDecisions }
  | { readonly kind: "acknowledge"; readonly about: Subject; readonly isAcknowledged: boolean }
  | { readonly kind: "discard"; readonly id: ClaimId };

function draftOf(drafts: Drafts, { id, uploadId }: Subject): ReviewSubmission {
  const draft = drafts.get(id);
  return draft !== undefined && draft.uploadId === uploadId
    ? draft
    : { uploadId, decisions: {}, isDuplicateAcknowledged: false };
}

function changeDrafts(drafts: Drafts, change: Change): Drafts {
  switch (change.kind) {
    case "decide": {
      const draft = draftOf(drafts, change.about);
      const decisions = { ...draft.decisions, ...change.changes };
      return new Map(drafts).set(change.about.id, { ...draft, decisions });
    }
    case "acknowledge":
      return new Map(drafts).set(change.about.id, {
        ...draftOf(drafts, change.about),
        isDuplicateAcknowledged: change.isAcknowledged,
      });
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
  const store = useReducer(changeDrafts, new Map<ClaimId, ReviewSubmission>());
  const [drafts] = store;
  const hasWork = [...drafts.values()].some(({ decisions }) => countDecisions(decisions) > 0);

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
  return (id) => countDecisions(drafts.get(id)?.decisions ?? {});
}

// The unsubmitted Review of one Claim.
export function useReviewDraft({ id, uploadId }: Subject) {
  const [drafts, dispatch] = useReviewDrafts();
  const about = { id, uploadId };
  const { decisions, isDuplicateAcknowledged } = draftOf(drafts, about);
  return {
    decisions,
    isDuplicateAcknowledged,
    acknowledgeDuplicate: (isAcknowledged: boolean) => {
      dispatch({ kind: "acknowledge", about, isAcknowledged });
    },
    decidedCount: countDecisions(decisions),
    // null takes the decision back.
    decide: (field: FieldKey, decision: FieldDecision | null) => {
      dispatch({ kind: "decide", about, changes: { [field]: decision ?? undefined } });
    },
    acceptAll: (fields: readonly FieldKey[]) => {
      const changes = Object.fromEntries(
        fields.map((field) => [field, { decision: "accept" } as const]),
      );
      dispatch({ kind: "decide", about, changes });
    },
    discard: () => {
      dispatch({ kind: "discard", id });
    },
  };
}
