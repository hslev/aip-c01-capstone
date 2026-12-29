import { createApiContext } from "@/shared/api";

// Who is signed in, for display only: what a user may do is decided by the
// APIs from the token, never by the browser.
export type StaffUser = {
  readonly displayName: string;
  // The Cognito groups in their token. The fakes have none.
  readonly groups?: readonly string[];
};

// Signing staff in and out. The Cognito adapter implements it on the deployed
// site; a fake backs component tests and the local demo mode.
export type AuthApi = {
  // null means signed out; a rejection means the session couldn't be checked.
  readonly currentUser: () => Promise<StaffUser | null>;
  // Proves to the APIs who is calling; null means signed out. Ask for it on each
  // call, because it is refreshed as it expires.
  readonly idToken: () => Promise<string | null>;
  // On the deployed site both leave the page for Cognito. Signing in comes back to the
  // page it began on, signing out to "/".
  readonly signIn: () => Promise<void>;
  readonly signOut: () => Promise<void>;
};

export const { ApiProvider: AuthApiProvider, useApi: useAuthApi } =
  createApiContext<AuthApi>("auth");
