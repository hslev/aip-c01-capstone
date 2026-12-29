// Before the schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

import { createHttpClient, failureOf } from "@/shared/api";

import type { Persona } from "./personas";

const RENEW_BEFORE_MS = 5 * 60_000;
// With a clock that runs fast every token looks old, and must not be renewed in a loop.
const SHORTEST_WAIT_MS = 60_000;
// Between two tries while the old token still works.
const TRY_AGAIN_MS = 30_000;
// Between the tries when there is no working token, so somebody is waiting. The service
// allows two requests a second.
const RETRY_WAITS_MS = [1000, 2000, 4000] as const;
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

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

// Whoever asks while an answer is on its way waits for the same one.
function shared(ask: () => Promise<string>): () => Promise<string> {
  let pending: Promise<string> | null = null;
  return () => {
    pending ??= ask().finally(() => {
      pending = null;
    });
    return pending;
  };
}

// Asks again only while waiting can help, which it can't with a broken test user, and not
// if a slow service has used up the time already.
async function withRetries(
  ask: () => Promise<string>,
  { retry = 0, startedAt = Date.now() } = {},
): Promise<string> {
  try {
    return await ask();
  } catch (error) {
    const wait = RETRY_WAITS_MS[retry];
    const isTooLate = Date.now() - startedAt >= DEADLINE_MS;
    if (wait === undefined || isTooLate || failureOf(error).kind !== "Unavailable") {
      throw error;
    }
    await sleep(wait);
    return withRetries(ask, { retry: retry + 1, startedAt });
  }
}

// Holds a Persona's token, in memory only, and replaces it before it expires. If that
// fails, it tries again until the old one has expired. From then on `current` asks, a few
// times if the service can't answer right now.
export function createPersonaToken(request: () => Promise<IssuedToken>): PersonaToken {
  let token = "";
  let expiresAt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const renewIn = (wait: number): void => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      renew().catch(() => {
        if (Date.now() + TRY_AGAIN_MS < expiresAt) {
          renewIn(TRY_AGAIN_MS);
        }
      });
    }, wait);
  };
  const renew = shared(async () => {
    const issued = await request();
    token = issued.id_token;
    expiresAt = Date.parse(issued.expires_at);
    renewIn(Math.max(expiresAt - Date.now() - RENEW_BEFORE_MS, SHORTEST_WAIT_MS));
    return token;
  });
  // Shared as a whole, or every caller would bring tries of its own.
  const replace = shared(() => withRetries(renew));

  return {
    current: () => (Date.now() < expiresAt ? Promise.resolve(token) : replace()),
  };
}
