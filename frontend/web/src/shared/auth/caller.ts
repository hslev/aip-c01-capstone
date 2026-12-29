export const STAFF_ROLES = ["adjuster", "claims-supervisor", "analyst", "admin"] as const;
export type StaffRole = (typeof STAFF_ROLES)[number];

// Who calls a feature's fake api. The real APIs read the same from the token. What each
// role may do is not known here: every fake holds its own feature's rules, as its API does.
export type Caller = {
  readonly id: string;
  readonly displayName: string;
  // null for a developer login, which has no staff role and no Region.
  readonly role: StaffRole | null;
  readonly region: string | null;
};
