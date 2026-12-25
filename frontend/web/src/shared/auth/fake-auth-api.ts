import type { AuthApi, StaffUser } from "./auth-api";

// In-memory session for component tests and the local demo mode. It starts
// afresh on every page load.
export function createFakeAuthApi({
  user,
  signedIn,
}: {
  user: StaffUser;
  signedIn: boolean;
}): AuthApi {
  let current = signedIn ? user : null;
  return {
    currentUser: () => Promise.resolve(current),
    idToken: () => Promise.resolve(current === null ? null : "fake-id-token"),
    signIn: () => {
      current = user;
      return Promise.resolve();
    },
    signOut: () => {
      current = null;
      return Promise.resolve();
    },
  };
}
