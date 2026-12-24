import "@/zod-setup";
import { expect, test } from "bun:test";
import { z } from "zod";

import { ApiError, createHttpClient } from "@/shared/api";

const Greeting = z.object({ greeting: z.string() });

function clientAnswering(
  answer: () => Promise<Response>,
  idToken: () => Promise<string | null> = () => Promise.resolve("token-1"),
) {
  const requests: Request[] = [];
  const client = createHttpClient({
    baseUrl: "https://site.example/api",
    idToken,
    fetchFn: (request) => {
      requests.push(request);
      return answer();
    },
  });
  return { client, requests };
}

async function failureOf(promise: Promise<unknown>): Promise<ApiError["failure"]> {
  try {
    await promise;
  } catch (error) {
    if (error instanceof ApiError) {
      return error.failure;
    }
    throw error;
  }
  throw new Error("expected the promise to reject");
}

function problem(status: number, type: string, errors: object[] = []): Response {
  return Response.json({ type, title: "x", status, detail: "x", errors }, { status });
}

// The gateway reads the ID token from this header, and takes it without a scheme.
test("a request carries the caller's ID token and returns the parsed body", async () => {
  const { client, requests } = clientAnswering(() =>
    Promise.resolve(Response.json({ greeting: "hello", added_later: 1 })),
  );

  expect(await client.request("/greetings", Greeting)).toEqual({ greeting: "hello" });
  expect(requests[0]?.url).toBe("https://site.example/api/greetings");
  expect(requests[0]?.headers.get("authorization")).toBe("token-1");
});

// The screens choose their message by category, so each must survive the trip.
test("a problem answer becomes a failure of its category, with the fields to change", async () => {
  const errors = [{ path: "/region", code: "enum" }];
  const invalid = clientAnswering(() => Promise.resolve(problem(422, "InvalidInput", errors)));
  const forbidden = clientAnswering(() => Promise.resolve(problem(403, "Forbidden")));

  expect(await failureOf(invalid.client.request("/x", Greeting))).toEqual({
    kind: "InvalidInput",
    errors,
  });
  expect(await failureOf(forbidden.client.request("/x", Greeting))).toEqual({ kind: "Forbidden" });
});

// The gateway's 401 is typed Forbidden too, but the way out is different: sign in.
test("a missing or refused token means signed out, not forbidden", async () => {
  const refused = clientAnswering(() => Promise.resolve(problem(401, "Forbidden")));
  const missing = clientAnswering(
    () => Promise.resolve(Response.json({})),
    () => Promise.resolve(null),
  );

  expect(await failureOf(refused.client.request("/x", Greeting))).toEqual({ kind: "SignedOut" });
  expect(await failureOf(missing.client.request("/x", Greeting))).toEqual({ kind: "SignedOut" });
  expect(missing.requests).toHaveLength(0);
});

// A dropped connection or a CDN's own error page carries no problem details, yet
// both are worth another try.
test("no answer, or a gateway error without problem details, is unavailable", async () => {
  const offline = clientAnswering(() => Promise.reject(new TypeError("Failed to fetch")));
  const noRefresh = clientAnswering(
    () => Promise.resolve(Response.json({})),
    () => Promise.reject(new Error("token refresh failed")),
  );
  const page = clientAnswering(() => Promise.resolve(new Response("<html>", { status: 504 })));

  expect(await failureOf(offline.client.request("/x", Greeting))).toEqual({ kind: "Unavailable" });
  expect(await failureOf(noRefresh.client.request("/x", Greeting))).toEqual({
    kind: "Unavailable",
  });
  expect(await failureOf(page.client.request("/x", Greeting))).toEqual({ kind: "Unavailable" });
});

// TypeScript can't see what a server really sent; only parsing can.
test("an answer that breaks the contract is an unexpected failure", async () => {
  const wrong = clientAnswering(() => Promise.resolve(Response.json({ greeting: 1 })));
  const broken = clientAnswering(() => Promise.resolve(problem(500, "about:blank")));

  expect(await failureOf(wrong.client.request("/x", Greeting))).toEqual({ kind: "Unexpected" });
  expect(await failureOf(broken.client.request("/x", Greeting))).toEqual({ kind: "Unexpected" });
});
