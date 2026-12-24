import { useQuery } from "@tanstack/react-query";

import { type ClaimDetail, useClaimsApi } from "../api/claims-api";

export { cropAround, fullPage, type PageArea, type Pdf } from "@/shared/pdf";

// A Claim's Proof of Loss, read once while somebody works on the Claim.
export function useClaimDocument({ id, uploadId }: Pick<ClaimDetail, "id" | "uploadId">) {
  const api = useClaimsApi();
  const query = useQuery({
    // Not below the Claims' own key: a Claim that changes keeps its document. But a
    // replaced one must never be shown for the new one, so the upload is in the key.
    queryKey: ["claim-document", id, uploadId],
    queryFn: () => api.getDocument(id),
    staleTime: Number.POSITIVE_INFINITY,
    // It is an open file with methods, not data to compare.
    structuralSharing: false,
  });
  return { document: query.data, hasFailed: query.isError };
}
