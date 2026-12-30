import { type ClaimsApi, createFakeClaimsApi, SAMPLE_CLAIMS } from "@/claims";
import { type AuthApi, type Caller, callerId, createFakeAuthApi } from "@/shared/auth";
import { createPersonaSwitch, type PersonaSwitch } from "@/shared/persona";

// A developer login: signed in, but without a staff role, so every api refuses it.
const DEVELOPER: Caller = {
  id: callerId("developer"),
  displayName: "Developer",
  role: null,
  region: null,
};

// Demo mode: `local` has no Cognito and no APIs, so it starts signed in, as the Persona
// this tab has chosen or else as "Developer", with sample data. Each feature's fake gets
// the caller and applies its own access rules.
export function createDemo(): {
  authApi: AuthApi;
  claimsApi: ClaimsApi;
  personaSwitch: PersonaSwitch;
} {
  const personaSwitch = createPersonaSwitch({ ownName: DEVELOPER.displayName });
  const caller: Caller = personaSwitch.current() ?? {
    // PROTOTYPE (#161): starts as the Adjuster who owns the Reviewed Claim.
    id: callerId("adjuster-fl"),
    displayName: "Adjuster (FL)",
    role: "adjuster",
    region: "FL",
  };
  const fakeAuth = createFakeAuthApi({ user: caller, signedIn: true });
  return {
    personaSwitch,
    authApi: {
      ...fakeAuth,
      signOut: () => {
        personaSwitch.forget();
        return fakeAuth.signOut();
      },
      // The fakes still know the Persona that signed out. A reload starts them afresh,
      // signed in as "Developer".
      signIn: () => {
        location.reload();
        return Promise.resolve();
      },
    },
    claimsApi: createFakeClaimsApi({ claims: SAMPLE_CLAIMS, readMs: 1500, caller }),
  };
}
