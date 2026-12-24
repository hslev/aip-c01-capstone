import { type Query, useQuery } from "@tanstack/react-query";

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

// Extraction takes about half a minute, and the pipeline gives up after some ten.
// So look often at first, then seldom, then stop: every look keeps the database
// awake, and a run that failed leaves its Claim in Extracting.
const FAST = { everyMs: 3000, looks: 40 } as const;
const SLOW = { everyMs: 15_000, looks: 45 } as const;
const MOST_LOOKS = FAST.looks + SLOW.looks;

// The Claim as last seen, and how often it has been looked at.
type Look = { readonly claim: ClaimDetail; readonly count: number };

function isBeingRead({ state, uploadId }: ClaimDetail): boolean {
  return state === "extracting" || (state === "opened" && uploadId !== null);
}

// One Claim with its fields, looked at again by itself while its Proof of Loss is
// being read. `pollMs` replaces the waits in tests.
export function useClaim(id: ClaimId, { pollMs }: { pollMs?: number | undefined } = {}) {
  const api = useClaimsApi();
  const query = useQuery({
    queryKey: [...CLAIMS_QUERY_KEY, "detail", id],
    queryFn: async ({ client, queryKey }): Promise<Look> => {
      const claim = await api.getClaim(id);
      // Once its fields have arrived, the Claim belongs among those awaiting a Review.
      updateClaimInList(client, claim);
      const last = client.getQueryData<Look>(queryKey);
      // Another document is another wait.
      const isSameWait = last !== undefined && last.claim.uploadId === claim.uploadId;
      return { claim, count: isSameWait ? last.count + 1 : 1 };
    },
    refetchInterval: ({ state: { data, status } }: Query<Look>) => {
      // After a failure that retries didn't cure, more of the same won't help.
      if (status !== "success" || data === undefined || !isBeingRead(data.claim)) {
        return false;
      }
      if (data.count >= MOST_LOOKS) {
        return false;
      }
      return pollMs ?? (data.count < FAST.looks ? FAST.everyMs : SLOW.everyMs);
    },
  });
  const isUnread = query.data !== undefined && isBeingRead(query.data.claim);
  const hasGivenUp = isUnread && query.data.count >= MOST_LOOKS;
  return {
    // undefined until it has arrived; stays if a later look fails.
    claim: query.data?.claim,
    failure: query.isError ? failureOf(query.error) : null,
    isLoading: query.isPending,
    // Failed at least once and trying again by itself.
    isWaiting: query.isFetching && query.failureCount > 0,
    // Its document is being read, and this hook keeps looking.
    isBeingRead: isUnread && !hasGivenUp && !query.isError,
    // It should have been read long ago, so this hook stopped looking.
    isOverdue: hasGivenUp && !query.isError,
  };
}
