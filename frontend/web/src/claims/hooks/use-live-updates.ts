import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import { useClaimsApi } from "../api/claims-api";
import { CLAIMS_QUERY_KEY } from "./use-claims";

// Asks the API again for whatever is on the screen whenever a Claim may have changed.
// Coming back to the tab does the same, by TanStack Query's own default.
export function useLiveUpdates({ isOn }: { isOn: boolean }): void {
  const api = useClaimsApi();
  const queryClient = useQueryClient();
  useEffect(
    () =>
      isOn
        ? api.onClaimsChanged(() => {
            void queryClient.invalidateQueries({ queryKey: CLAIMS_QUERY_KEY });
          })
        : undefined,
    [api, isOn, queryClient],
  );
}
