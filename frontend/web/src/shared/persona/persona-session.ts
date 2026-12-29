import { ApiError, failureOf } from "@/shared/api";
import type { AuthApi, StaffUser } from "@/shared/auth";

import { createListeners } from "./listeners";
import { type PersonaStatus, type PersonaSwitch, READY } from "./persona-switch";
import { createPersonaToken, requestPersonaToken } from "./persona-token";
import type { Persona } from "./personas";
import { readStoredPersona } from "./stored-persona";

// The Cognito group in infra/stacks/dev-tools. Read here to know what to show; the token
// service decides who gets a token.
const DEVELOPER_GROUP = "developer";

const WAITING: PersonaStatus = { kind: "waiting" };
const SIGNED_OUT: PersonaStatus = { kind: "signedOut" };

// Who signed in, which Persona they chose, and how far that got.
function createState(own: AuthApi, chosen: Persona | null) {
  const { onChange, notify } = createListeners();
  // null while nobody is signed in, as far as this page knows.
  let ownUser: StaffUser | null = null;
  // Of the Persona's token.
  let status: PersonaStatus = WAITING;

  const isDeveloper = (): boolean => ownUser?.groups?.includes(DEVELOPER_GROUP) ?? false;
  // For anybody but a developer a stored id counts for nothing.
  const current = (): Persona | null => (isDeveloper() ? chosen : null);
  const checkOwnUser = async (): Promise<StaffUser | null> => {
    ownUser = await own.currentUser();
    notify();
    return ownUser;
  };
  return {
    // What the PersonaSwitch shows of it.
    shown: {
      onChange,
      current,
      ownName: () => (isDeveloper() ? (ownUser?.displayName ?? null) : null),
      status: () => {
        if (ownUser === null && chosen !== null) {
          return SIGNED_OUT;
        }
        return current() === null ? READY : status;
      },
    },
    change: (next: PersonaStatus): void => {
      if (next !== status) {
        status = next;
        notify();
      }
    },
    isSignedIn: () => ownUser !== null,
    checkOwnUser,
    // false if Cognito couldn't be asked.
    isOwnSessionOver: async (): Promise<boolean> => {
      try {
        return (await checkOwnUser()) === null;
      } catch {
        return false;
      }
    },
  };
}

type State = ReturnType<typeof createState>;

// The Persona's token as the app gets it, with `state` saying how each request went.
function createTokenSource(
  state: State,
  { own, devToolsUrl }: PersonaSessionOptions,
): { idToken: () => Promise<string | null>; start: () => void } {
  const token = createPersonaToken(async () => {
    const persona = state.shown.current();
    if (persona === null || devToolsUrl === undefined) {
      throw new Error("no Persona, or no address to ask for its token");
    }
    return requestPersonaToken(persona, { devToolsUrl, idToken: own.idToken });
  });

  const fail = async (error: unknown): Promise<null> => {
    const { kind } = failureOf(error);
    // The service also answers this to a token that this browser still takes for good.
    if (kind === "SignedOut" && (await state.isOwnSessionOver())) {
      return null;
    }
    state.change({
      kind: "failed",
      failure: devToolsUrl === undefined ? "NotConfigured" : kind,
    });
    throw error;
  };

  const idToken = async (): Promise<string | null> => {
    if (state.shown.status().kind === "failed") {
      // Only `start` asks again, or the failure page would come and go by itself.
      throw new ApiError({ kind: "Unavailable" });
    }
    try {
      const current = await token.current();
      state.change(READY);
      return current;
    } catch (error) {
      return fail(error);
    }
  };

  return {
    idToken,
    start: () => {
      state.change(WAITING);
      // `state` says how it went.
      idToken().catch(() => {});
    },
  };
}

export type PersonaSessionOptions = {
  // The developer's own sign-in.
  readonly own: AuthApi;
  // Where the token service is, from config.json.
  readonly devToolsUrl: string | undefined;
};

// Puts a Persona's real test user in the place of the developer who signed in, for
// deployed `dev`. While a Persona is chosen, `authApi` never hands out the developer's own
// token: not while it waits, not after a failure, not on the way out.
export function createPersonaSession(options: PersonaSessionOptions): {
  authApi: AuthApi;
  personaSwitch: PersonaSwitch;
} {
  const { own } = options;
  const stored = readStoredPersona();
  const state = createState(own, stored.persona);
  const token = createTokenSource(state, options);
  let isSigningOut = false;

  const currentUser = async (): Promise<StaffUser | null> => {
    const ownUser = await state.checkOwnUser();
    const persona = state.shown.current();
    if (state.shown.status() === WAITING) {
      token.start();
    }
    return persona ?? ownUser;
  };

  return {
    authApi: {
      currentUser,
      idToken: async () => {
        if (isSigningOut || (!state.isSignedIn() && (await currentUser()) === null)) {
          return null;
        }
        return state.shown.current() === null ? own.idToken() : token.idToken();
      },
      signIn: own.signIn,
      signOut: async () => {
        // First, because signing out leaves the page.
        stored.clear();
        isSigningOut = true;
        try {
          await own.signOut();
        } catch (error) {
          isSigningOut = false;
          throw error;
        }
      },
    },
    personaSwitch: {
      isImitation: false,
      ...state.shown,
      become: stored.become,
      retry: token.start,
    },
  };
}
