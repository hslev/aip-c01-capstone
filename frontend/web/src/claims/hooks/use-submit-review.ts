import { type InfiniteData, useMutation, useQueryClient } from "@tanstack/react-query";

import { ApiError, failureOf } from "@/shared/api";

import {
  type ClaimId,
  type ClaimPage,
  type ClaimsApi,
  type ClaimSummary,
  FIELD_KEYS,
  type FieldKey,
  type ReviewDecisions,
  useClaimsApi,
} from "../api/claims-api";
import { CLAIMS_QUERY_KEY } from "./use-claims";

// Sent twice, a Review is refused the second time. If the first answer got lost, the
// Claim says so itself: it is Reviewed, and only an Adjuster it belongs to can do that.
async function submitOnce(
  api: ClaimsApi,
  id: ClaimId,
  decisions: ReviewDecisions,
): Promise<ClaimSummary> {
  try {
    return await api.submitReview(id, decisions);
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

function withClaim(
  list: InfiniteData<ClaimPage> | undefined,
  { id, state }: ClaimSummary,
): InfiniteData<ClaimPage> | undefined {
  return (
    list && {
      ...list,
      pages: list.pages.map((page) => ({
        ...page,
        claims: page.claims.map((claim) => (claim.id === id ? { ...claim, state } : claim)),
      })),
    }
  );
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

// Submits the Review of one Claim.
export function useSubmitReview(
  id: ClaimId,
  { onReviewed }: { onReviewed: (claim: ClaimSummary) => void },
) {
  const api = useClaimsApi();
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: (decisions: ReviewDecisions) => submitOnce(api, id, decisions),
    onSuccess: (claim) => {
      // The list shows it at once and is then asked for again, like the Claim itself.
      queryClient.setQueryData<InfiniteData<ClaimPage>>(CLAIMS_QUERY_KEY, (list) =>
        withClaim(list, claim),
      );
      void queryClient.invalidateQueries({ queryKey: CLAIMS_QUERY_KEY });
      onReviewed(claim);
    },
  });
  const sent = mutation.variables;
  const refusals = refusalsOf(mutation.error);
  return {
    submit: (decisions: ReviewDecisions) => {
      mutation.mutate(decisions);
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
