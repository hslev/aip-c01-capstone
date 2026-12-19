import { useQuery } from "@tanstack/react-query";

import { useClaimsApi } from "../api/claims-api";

// Server state goes through TanStack Query here, so pages never call the api.
export function useClaims() {
  const api = useClaimsApi();
  return useQuery({ queryKey: ["claims"], queryFn: api.listClaims });
}
