import { useQuery } from "@tanstack/react-query";

import { failureOf } from "@/shared/api";

import { type ClaimDetail, type ClaimId, useClaimsApi } from "../api/claims-api";
import { CLAIMS_QUERY_KEY, updateClaimInList } from "./use-claims";

export type {
  ClaimDetail,
  ClaimField,
  ClaimWarning,
  ExtractionFailure,
  FieldKey,
  LikelyDuplicate,
  ReviewedField,
} from "../api/claims-api";

function isBeingRead({ state, uploadId }: ClaimDetail): boolean {
  return state === "extracting" || (state === "opened" && uploadId !== null);
}

// One Claim with its fields.
export function useClaim(id: ClaimId) {
  const api = useClaimsApi();
  const query = useQuery({
    queryKey: [...CLAIMS_QUERY_KEY, "detail", id],
    queryFn: async ({ client }) => {
      const claim = await api.getClaim(id);
      // Once its fields have arrived, the Claim belongs among those awaiting a Review.
      updateClaimInList(client, claim);
      return claim;
    },
  });
  return {
    // undefined until it has arrived; stays if a later look fails.
    claim: query.data,
    failure: query.isError ? failureOf(query.error) : null,
    isLoading: query.isPending,
    // Failed at least once and trying again by itself.
    isWaiting: query.isFetching && query.failureCount > 0,
    // Its document is being read, and useLiveUpdates says when that is done.
    isBeingRead: query.data !== undefined && isBeingRead(query.data) && !query.isError,
  };
}
