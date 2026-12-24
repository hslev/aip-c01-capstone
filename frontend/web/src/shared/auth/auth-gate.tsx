import type { ReactNode } from "react";

import { Button } from "@/shared/ui/button";

import { useCurrentUser, useSignIn } from "./use-auth";

// Shows the app only to a signed-in user. This is convenience, not security:
// the site's files are public, and the APIs check the token on every call.
export function AuthGate({ children }: { children: ReactNode }) {
  const user = useCurrentUser();

  if (user.isPending) {
    return <output className="block p-6">Checking your session…</output>;
  }
  if (user.isError) {
    return (
      <p role="alert" className="p-6 text-destructive">
        Your session could not be checked. Reload to try again.
      </p>
    );
  }
  return user.data === null ? <SignInPage /> : children;
}

// A button, not an automatic redirect: after signing out, a redirect would send
// the user straight back to the sign-in form as if signing out had failed.
function SignInPage() {
  const signIn = useSignIn();

  return (
    <main className="mx-auto flex max-w-4xl flex-col items-start gap-4 p-6">
      <h1 className="text-2xl font-semibold">Flood claims</h1>
      <p>Sign in with your staff account to continue.</p>
      <Button
        disabled={signIn.isPending}
        onClick={() => {
          signIn.mutate();
        }}
      >
        Sign in
      </Button>
      {signIn.isError && (
        <p role="alert" className="text-destructive">
          Sign-in could not start. Reload to try again.
        </p>
      )}
    </main>
  );
}
