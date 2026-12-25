// Before the generated schemas are built: see zod-setup.ts.
import "@/zod-setup";
import { Problem } from "@capstone/api-client";
import type { z } from "zod";

import { ApiError, type ApiFailure } from "./api-error";

export type HttpClientOptions = {
  readonly baseUrl: string;
  // null means nobody is signed in any more.
  readonly idToken: () => Promise<string | null>;
  // Injectable so tests can answer without a server.
  readonly fetchFn?: (request: Request) => Promise<Response>;
};

export type HttpRequestInit = {
  readonly method?: "GET" | "POST" | "PUT" | "DELETE";
  readonly body?: unknown;
  readonly headers?: Readonly<Record<string, string>>;
};

export type HttpClient = {
  // Rejects only with an ApiError.
  readonly request: <T extends z.ZodType>(
    path: string,
    schema: T,
    init?: HttpRequestInit,
  ) => Promise<z.output<T>>;
};

const HTTP_UNAUTHORIZED = 401;
const GATEWAY_ERRORS = new Set([502, 503, 504]);

async function jsonOf(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    // Not JSON, such as a CDN's own error page. The schema rejects it next.
    return null;
  }
}

async function failureFrom(response: Response): Promise<ApiFailure> {
  if (response.status === HTTP_UNAUTHORIZED) {
    return { kind: "SignedOut" };
  }
  const problem = Problem.safeParse(await jsonOf(response));
  if (!problem.success) {
    return { kind: GATEWAY_ERRORS.has(response.status) ? "Unavailable" : "Unexpected" };
  }
  const { type, errors } = problem.data;
  switch (type) {
    case "InvalidInput":
      return { kind: type, errors };
    case "about:blank":
      return { kind: "Unexpected" };
    case "NotFound":
    case "Conflict":
    case "Forbidden":
    case "Unavailable":
    case "UpstreamFailed":
      return { kind: type };
    default:
      return type satisfies never;
  }
}

// Calls this system's HTTP APIs as the signed-in user. Answers are parsed with
// the generated schemas, never cast, and every failure is an ApiError.
export function createHttpClient({
  baseUrl,
  idToken,
  fetchFn = (request) => fetch(request),
}: HttpClientOptions): HttpClient {
  async function currentToken(): Promise<string | null> {
    try {
      return await idToken();
    } catch (error) {
      // Refreshing an expired token failed, most likely for lack of a network.
      throw new ApiError({ kind: "Unavailable" }, { cause: error });
    }
  }

  async function send(path: string, init: HttpRequestInit): Promise<Response> {
    const token = await currentToken();
    if (token === null) {
      throw new ApiError({ kind: "SignedOut" });
    }
    const request = new Request(`${baseUrl}${path}`, {
      method: init.method ?? "GET",
      headers: { "Content-Type": "application/json", ...init.headers, Authorization: token },
      ...(init.body === undefined ? {} : { body: JSON.stringify(init.body) }),
    });
    try {
      return await fetchFn(request);
    } catch (error) {
      throw new ApiError({ kind: "Unavailable" }, { cause: error });
    }
  }

  return {
    request: async (path, schema, init = {}) => {
      const response = await send(path, init);
      if (!response.ok) {
        throw new ApiError(await failureFrom(response));
      }
      const parsed = schema.safeParse(await jsonOf(response));
      if (!parsed.success) {
        throw new ApiError({ kind: "Unexpected" }, { cause: parsed.error });
      }
      return parsed.data;
    },
  };
}
