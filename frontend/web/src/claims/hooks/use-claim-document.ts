import { useQuery } from "@tanstack/react-query";

import { type ClaimId, useClaimsApi } from "../api/claims-api";

export { cropAround, fullPage, type PageArea, type Pdf } from "@/shared/pdf";

// A Claim's Proof of Loss, read once while somebody works on the Claim.
export function useClaimDocument(id: ClaimId) {
  const api = useClaimsApi();
  const query = useQuery({
    // Not below the Claims' own key: a Claim that changes keeps its document.
    queryKey: ["claim-document", id],
    queryFn: () => api.getDocument(id),
    staleTime: Number.POSITIVE_INFINITY,
    // It is an open file with methods, not data to compare.
    structuralSharing: false,
  });
  return { document: query.data, hasFailed: query.isError };
}
