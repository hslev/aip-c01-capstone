// Before the schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

export const STAFF_ROLES = ["adjuster", "claims-supervisor", "analyst", "admin"] as const;
export type StaffRole = (typeof STAFF_ROLES)[number];

// In demo mode a Persona's id, or "developer".
const CallerId = z.string().min(1).brand<"CallerId">();
export type CallerId = z.infer<typeof CallerId>;

export function callerId(raw: string): CallerId {
  return CallerId.parse(raw);
}

// Who calls a feature's fake api. The real APIs read the same from the token. What each
// role may do is not known here: every fake holds its own feature's rules, as its API does.
export type Caller = {
  readonly id: CallerId;
  readonly displayName: string;
  // null for a developer login, which has no staff role and no Region.
  readonly role: StaffRole | null;
  readonly region: string | null;
};
