import { useMutation, useQueryClient } from "@tanstack/react-query";

import { ApiError, failureOf } from "@/shared/api";

import {
  type ClaimDetail,
  type ClaimId,
  type ClaimsApi,
  type ClaimSummary,
  FIELD_KEYS,
  type FieldKey,
  type ReviewDecisions,
  type ReviewSubmission,
  useClaimsApi,
} from "../api/claims-api";
import { useReviewDraft } from "../state/review-drafts";
import { CLAIMS_QUERY_KEY, updateClaimInList } from "./use-claims";

// Sent twice, a Review is refused the second time. If the first answer got lost, the
// Claim says so itself: it is Reviewed, and only an Adjuster it belongs to can do that.
async function submitOnce(
  api: ClaimsApi,
  id: ClaimId,
  review: ReviewSubmission,
): Promise<ClaimSummary> {
  try {
    return await api.submitReview(id, review);
  } catch (error) {
    if (failureOf(error).kind === "Conflict") {
      const claim = await api.getClaim(id);
      if (claim.state === "reviewed") {
        return claim;
      }
    }
    throw error;
  }
}

export type FieldRefusal = { readonly field: FieldKey; readonly code: string };

function refusalsOf(error: unknown): readonly FieldRefusal[] {
  if (!(error instanceof ApiError) || error.failure.kind !== "InvalidInput") {
    return [];
  }
  const { errors } = error.failure;
  return FIELD_KEYS.flatMap((field) => {
    const problem = errors.find(({ path }) => path === `/fields/${field}`);
    return problem === undefined ? [] : [{ field, code: problem.code }];
  });
}

// Submits the Review of one Claim. `onReviewed` is only for whoever still looks at that
// Claim: it isn't called after they left it.
export function useSubmitReview(
  claim: Pick<ClaimDetail, "id" | "uploadId">,
  { onReviewed }: { onReviewed: (claim: ClaimSummary) => void },
) {
  const api = useClaimsApi();
  const queryClient = useQueryClient();
  const { discard, isDuplicateAcknowledged } = useReviewDraft(claim);
  const mutation = useMutation({
    mutationFn: (review: ReviewSubmission) => submitOnce(api, claim.id, review),
    onSuccess: (reviewed) => {
      // The list shows it at once and is then asked for again, like the Claim itself.
      updateClaimInList(queryClient, reviewed);
      void queryClient.invalidateQueries({ queryKey: CLAIMS_QUERY_KEY });
      discard();
    },
  });
  const sent = mutation.variables?.decisions;
  const refusals = refusalsOf(mutation.error);
  return {
    submit: (decisions: ReviewDecisions) => {
      const { uploadId } = claim;
      mutation.mutate({ uploadId, decisions, isDuplicateAcknowledged }, { onSuccess: onReviewed });
    },
    // What is wrong with each field as it was sent, in the order of the form. Once its
    // decision is another one, the refusal no longer says anything about it.
    refusalsFor: (decisions: ReviewDecisions) =>
      refusals.filter(({ field }) => decisions[field] === sent?.[field]),
    // Every field that was refused, also after its decision has changed.
    refusedFields: refusals.map(({ field }) => field),
    // Changes with every refusal, and is 0 without one.
    refusedAt: refusals.length > 0 ? mutation.submittedAt : 0,
    // Why it failed, unless fields say so themselves.
    failure: mutation.isError && refusals.length === 0 ? failureOf(mutation.error) : null,
    isSubmitting: mutation.isPending,
    // Failed at least once and trying again by itself.
    isWaiting: mutation.isPending && mutation.failureCount > 0,
  };
}
