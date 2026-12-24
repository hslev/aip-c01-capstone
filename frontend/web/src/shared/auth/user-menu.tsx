import { Button } from "@/shared/ui/button";

import { useCurrentUser, useSignOut } from "./use-auth";

// Who is signed in, and the way out. Rendered inside the AuthGate.
export function UserMenu() {
  const user = useCurrentUser();
  const signOut = useSignOut();

  return (
    <div className="flex items-center gap-4">
      <span>{user.data?.displayName}</span>
      <Button
        variant="outline"
        disabled={signOut.isPending}
        onClick={() => {
          signOut.mutate();
        }}
      >
        Sign out
      </Button>
      {signOut.isError && (
        <p role="alert" className="text-destructive">
          Signing out failed. Try again.
        </p>
      )}
    </div>
  );
}
