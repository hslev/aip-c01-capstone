import { createContext, type ReactNode, useContext } from "react";

// Each feature declares its own api type in its `api/` layer and gets a
// provider and hook for it here, so shared/ never needs to know a feature.
// The real api is injected in production, a fake in tests and demo mode.
export function createApiContext<T>(feature: string) {
  const ApiContext = createContext<T | null>(null);

  function ApiProvider({ api, children }: { api: T; children: ReactNode }) {
    return <ApiContext value={api}>{children}</ApiContext>;
  }

  function useApi(): T {
    const api = useContext(ApiContext);
    if (api === null) {
      throw new Error(`the ${feature} api needs its provider above it`);
    }
    return api;
  }

  return { ApiProvider, useApi } as const;
}
