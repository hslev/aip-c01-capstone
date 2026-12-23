// Before any schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

import { createApiContext } from "@/shared/api";

// The typed interface the claims feature reads server data through. Today only
// the in-memory fake implements it; #12 adds the HTTP implementation over the
// generated client, which parses responses with Zod (never casts).

// A branded string: a PolicyId (or any plain string) can't be passed as a
// ClaimId. Zod's brand makes parsing the only way to get one, never a cast.
const ClaimIdSchema = z.string().min(1).brand<"ClaimId">();
export type ClaimId = z.infer<typeof ClaimIdSchema>;

export function claimId(raw: string): ClaimId {
  return ClaimIdSchema.parse(raw);
}

export type ClaimSummary = {
  readonly id: ClaimId;
  // Model-generated text: render it only through `ModelOutput`.
  readonly summary: string;
};

export type ClaimsApi = {
  readonly listClaims: () => Promise<readonly ClaimSummary[]>;
};

export const { ApiProvider: ClaimsApiProvider, useApi: useClaimsApi } =
  createApiContext<ClaimsApi>("claims");
