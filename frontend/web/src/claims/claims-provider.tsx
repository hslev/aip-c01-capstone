import type { ReactNode } from "react";

import { type ClaimsApi, ClaimsApiProvider } from "./api/claims-api";
import { ReviewDraftsProvider } from "./state/review-drafts";

// What the claims pages need above them. It goes above the router, so that an
// unsubmitted Review outlives every change of page.
export function ClaimsProvider({ api, children }: { api: ClaimsApi; children: ReactNode }) {
  return (
    <ClaimsApiProvider api={api}>
      <ReviewDraftsProvider>{children}</ReviewDraftsProvider>
    </ClaimsApiProvider>
  );
}
