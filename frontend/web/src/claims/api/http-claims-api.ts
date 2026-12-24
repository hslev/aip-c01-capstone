// Before the generated schemas are built: see zod-setup.ts.
import "@/zod-setup";
import {
  ClaimPage as ClaimPageSchema,
  ClaimSummary as ClaimSummarySchema,
} from "@capstone/api-client";
import type { z } from "zod";

import { createHttpClient, type HttpClientOptions } from "@/shared/api";

import { claimId, type ClaimsApi, type ClaimSummary, toOpenClaimRequest } from "./claims-api";

function toSummary(answer: z.output<typeof ClaimSummarySchema>): ClaimSummary {
  return {
    id: claimId(answer.claim_id),
    claimNumber: answer.claim_number,
    state: answer.state,
    policyholderName: answer.policyholder_name,
  };
}

// The Claims Handling API over HTTP (backend/claims-handling/api).
export function createHttpClaimsApi(options: HttpClientOptions): ClaimsApi {
  const http = createHttpClient(options);
  return {
    listClaims: async (cursor) => {
      const query = cursor === null ? "" : `?${new URLSearchParams({ cursor }).toString()}`;
      const page = await http.request(`/claims${query}`, ClaimPageSchema);
      return { claims: page.claims.map(toSummary), nextCursor: page.next_cursor };
    },
    openClaimByForm: async (details, idempotencyKey) => {
      const opened = await http.request("/claims", ClaimSummarySchema, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: toOpenClaimRequest(details),
      });
      return toSummary(opened);
    },
  };
}
