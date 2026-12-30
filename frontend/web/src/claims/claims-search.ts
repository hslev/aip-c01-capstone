// Before any schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

import { claimId } from "./api/claims-api";

// The search params of the claims route. `open` names the Claim on the screen, so
// that Back returns to the list and a link leads to the Claim. Nonsense opens the list.
export const ClaimsSearch = z.object({
  open: z.string().min(1).transform(claimId).optional().catch(undefined),
  // PROTOTYPE (#161)
  variant: z.string().optional().catch(undefined),
  scenario: z.string().optional().catch(undefined),
  view: z.string().optional().catch(undefined),
  add: z.string().optional().catch(undefined),
});
