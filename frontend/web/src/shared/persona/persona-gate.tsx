import { type ReactNode, useEffect, useSyncExternalStore } from "react";

import { useCheckSession } from "@/shared/auth";
import { Button } from "@/shared/ui/button";

import type { PersonaFailure, PersonaSwitch } from "./persona-switch";

// Shows the app only once it can be used as the chosen Persona, and never as the
// developer instead. Goes inside the AuthGate.
export function PersonaGate({
  personaSwitch,
  children,
}: {
  personaSwitch: PersonaSwitch;
  children: ReactNode;
}) {
  const status = useSyncExternalStore(personaSwitch.onChange, personaSwitch.status);
  const name = personaSwitch.current()?.displayName ?? "";

  switch (status.kind) {
    case "ready":
      return children;
    case "waiting":
      return <output className="block p-6">Signing in as {name}…</output>;
    case "failed":
      return <FailurePage name={name} failure={status.failure} personaSwitch={personaSwitch} />;
    case "signedOut":
      return <BackToSignIn />;
    default:
      return status satisfies never;
  }
}

function reasonFor(failure: PersonaFailure): string {
  switch (failure) {
    case "NotConfigured":
      return "This site's config.json has no devToolsUrl, so it doesn't know where to ask for a Persona's token. Deploy the dev-tools stack, then the web stack.";
    case "Unavailable":
      return "The Persona token service is busy or can't be reached. Try again in a few seconds.";
    case "UpstreamFailed":
      return "This Persona's test user can't sign in.";
    case "NotFound":
      return "The Persona token service doesn't know this Persona. Deploy the dev-tools stack.";
    case "Forbidden":
    case "SignedOut":
      return "The Persona token service refused your own sign-in.";
    case "InvalidInput":
    case "Conflict":
    case "Unexpected":
      return "The Persona token service gave an answer that this page doesn't understand.";
    default:
      return failure satisfies never;
  }
}

function FailurePage({
  name,
  failure,
  personaSwitch: { retry, become },
}: {
  name: string;
  failure: PersonaFailure;
  personaSwitch: PersonaSwitch;
}) {
  return (
    <main className="mx-auto flex max-w-4xl flex-col items-start gap-4 p-6">
      <h1 className="text-2xl font-semibold">Couldn't sign in as {name}</h1>
      <p role="alert">{reasonFor(failure)}</p>
      <p>
        If the Persona's test user is missing or broken, this repairs it:{" "}
        <code className="font-mono text-sm">mise run //infra:users:personas</code>
      </p>
      <div className="flex gap-2">
        <Button onClick={retry}>Try again</Button>
        <Button
          variant="outline"
          onClick={() => {
            become(null);
          }}
        >
          Back to myself
        </Button>
      </div>
    </main>
  );
}

// The AuthGate still shows what it last heard, so it has to ask again.
function BackToSignIn() {
  const checkSession = useCheckSession();
  useEffect(() => {
    void checkSession();
  }, [checkSession]);
  return null;
}
