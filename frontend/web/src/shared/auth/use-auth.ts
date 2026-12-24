import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuthApi } from "./auth-api";

export function useCurrentUser() {
  const api = useAuthApi();
  return useQuery({ queryKey: ["auth", "current-user"], queryFn: api.currentUser });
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
