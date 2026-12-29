// Before the schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

import { createHttpClient } from "@/shared/api";

import type { Persona } from "./personas";

const RENEW_BEFORE_MS = 5 * 60_000;
// With a clock that runs fast every token looks old, and must not be renewed in a loop.
const SHORTEST_WAIT_MS = 60_000;
// API Gateway gives up after 29 s.
const DEADLINE_MS = 30_000;

// As backend/tooling/persona-tokens answers.
const IssuedToken = z.object({ id_token: z.string().min(1), expires_at: z.iso.datetime() });
type IssuedToken = z.output<typeof IssuedToken>;

export type PersonaToken = {
  // Asks for a new one only if there is none that still works.
  readonly current: () => Promise<string>;
};

// Asks the Persona token service, which only a developer's own token opens. Rejects with
// an ApiError.
export function requestPersonaToken(
  persona: Persona,
  { devToolsUrl, idToken }: { devToolsUrl: string; idToken: () => Promise<string | null> },
): Promise<IssuedToken> {
  const http = createHttpClient({
    baseUrl: devToolsUrl,
    idToken,
    fetchFn: (request) => fetch(request, { signal: AbortSignal.timeout(DEADLINE_MS) }),
  });
  return http.request("/persona-token", IssuedToken, {
    method: "POST",
    body: { persona_id: persona.id },
  });
}

// Holds a Persona's token, in memory only, and replaces it before it expires. If that
// fails, the old one is good for a few more minutes, and `current` asks again after them.
export function createPersonaToken(request: () => Promise<IssuedToken>): PersonaToken {
  let token = "";
  let expiresAt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let pending: Promise<string> | null = null;

  const ask = async (): Promise<string> => {
    const issued = await request();
    token = issued.id_token;
    expiresAt = Date.parse(issued.expires_at);
    clearTimeout(timer);
    const wait = Math.max(expiresAt - Date.now() - RENEW_BEFORE_MS, SHORTEST_WAIT_MS);
    timer = setTimeout(() => {
      renew().catch(() => {});
    }, wait);
    return token;
  };
  // Whoever asks meanwhile waits for the same answer.
  const renew = (): Promise<string> => {
    pending ??= ask().finally(() => {
      pending = null;
    });
    return pending;
  };

  return {
    current: () => (Date.now() < expiresAt ? Promise.resolve(token) : renew()),
  };
}
