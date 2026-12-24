import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { failureOf } from "@/shared/api";

import { type ClaimDetails, type ClaimSummary, useClaimsApi } from "../api/claims-api";
import { CLAIMS_QUERY_KEY } from "./use-claims";

export { parseClaimDetails, type Region, REGIONS } from "../api/claims-api";

type Attempt = { readonly details: ClaimDetails; readonly idempotencyKey: string };

function isSame(a: ClaimDetails, b: ClaimDetails): boolean {
  return (
    a.policyNumber === b.policyNumber && a.dateOfLoss === b.dateOfLoss && a.region === b.region
  );
}

// Opens a Claim from typed details. Sending the same details again keeps the
// idempotency key: the first try may have opened the Claim although its answer
// got lost, and the API then returns that one instead of opening another.
export function useOpenClaim({ onOpened }: { onOpened: (claim: ClaimSummary) => void }) {
  const api = useClaimsApi();
  const queryClient = useQueryClient();
  const lastAttempt = useRef<Attempt | null>(null);
  const mutation = useMutation({
    mutationFn: ({ details, idempotencyKey }: Attempt) =>
      api.openClaimByForm(details, idempotencyKey),
    // Not awaited: the Claim is open, whether or not the list reloads.
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CLAIMS_QUERY_KEY });
    },
  });
  return {
    open: (details: ClaimDetails) => {
      const last = lastAttempt.current;
      const attempt =
        last !== null && isSame(last.details, details)
          ? last
          : { details, idempotencyKey: crypto.randomUUID() };
      lastAttempt.current = attempt;
      mutation.mutate(attempt, { onSuccess: onOpened });
    },
    failure: mutation.isError ? failureOf(mutation.error) : null,
    isOpening: mutation.isPending,
    // Failed at least once and trying again by itself.
    isWaiting: mutation.isPending && mutation.failureCount > 0,
  };
}
