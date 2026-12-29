import type { ApiFailure } from "@/shared/api";

import { createListeners } from "./listeners";
import type { Persona } from "./personas";
import { readStoredPersona } from "./stored-persona";

// Why there is no token for the Persona. "NotConfigured": config.json has no address.
export type PersonaFailure = ApiFailure["kind"] | "NotConfigured";

export type PersonaStatus =
  // Yourself, or a Persona the app can be used as.
  | { readonly kind: "ready" }
  | { readonly kind: "waiting" }
  | { readonly kind: "failed"; readonly failure: PersonaFailure }
  // The developer's own sign-in is gone, and with it the way to a Persona's token.
  | { readonly kind: "signedOut" };

export const READY: PersonaStatus = { kind: "ready" };

export type PersonaSwitch = {
  // Whether a Persona is only imitated by fakes, or a real user of the real APIs.
  readonly isImitation: boolean;
  // Whoever uses the app as no Persona; null while nobody is signed in who may switch.
  readonly ownName: () => string | null;
  // The Persona this tab works as; null is yourself.
  readonly current: () => Persona | null;
  readonly status: () => PersonaStatus;
  // Calls back when any of these change without a reload, until the function it returns
  // is called.
  readonly onChange: (listener: () => void) => () => void;
  readonly become: (persona: Persona | null) => void;
  // After a failure.
  readonly retry: () => void;
};

// For fakes, which need no sign-in and so never wait or fail. `forget` is for signing
// out: the next sign-in is as yourself.
export function createPersonaSwitch({
  ownName,
}: {
  ownName: string;
}): PersonaSwitch & { readonly forget: () => void } {
  const stored = readStoredPersona();
  const { onChange, notify } = createListeners();
  let current = stored.persona;
  return {
    isImitation: true,
    ownName: () => ownName,
    current: () => current,
    status: () => READY,
    onChange,
    become: stored.become,
    retry: () => {},
    forget: () => {
      stored.clear();
      current = null;
      notify();
    },
  };
}
