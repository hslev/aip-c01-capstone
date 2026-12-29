import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuthApi } from "./auth-api";

const CURRENT_USER = ["auth", "current-user"] as const;

export function useCurrentUser() {
  const api = useAuthApi();
  return useQuery({ queryKey: CURRENT_USER, queryFn: api.currentUser });
}

// For whoever finds out that the session has ended: the AuthGate then asks again.
export function useCheckSession(): () => Promise<void> {
  const queryClient = useQueryClient();
  return () => queryClient.resetQueries({ queryKey: CURRENT_USER });
}

export function useSignIn() {
  const api = useAuthApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.signIn,
    onSuccess: async () => queryClient.resetQueries(),
  });
}

export function useSignOut() {
  const api = useAuthApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.signOut,
    // Drops every cached answer, not only the user: the next person to sign in
    // on this machine must not see the previous one's data.
    onSuccess: async () => queryClient.resetQueries(),
  });
}
