import { expect, test } from "bun:test";

import { loadConfig } from "./config";

// Runtime config arrives as untrusted JSON from /config.json, written by
// OpenTofu at deploy time; it must be parsed, never trusted.
const valid = {
  apiUrl: "https://api.example.com",
  cognito: {
    userPoolId: "eu-central-1_example",
    userPoolClientId: "example-client-id",
    domain: "auth.example.com",
  },
};

function serving(body: unknown, status = 200): () => Promise<Response> {
  return () => Promise.resolve(Response.json(body, { status }));
}

async function rejectionOf(promise: Promise<unknown>): Promise<string> {
  try {
    await promise;
  } catch (error) {
    return String(error);
  }
  throw new Error("expected the promise to reject");
}

test("a well-formed config.json loads into typed config", async () => {
  expect(await loadConfig(serving(valid))).toEqual(valid);
});

test("a config.json with a missing field is rejected at startup", async () => {
  const { apiUrl: _dropped, ...missingApiUrl } = valid;

  expect(await rejectionOf(loadConfig(serving(missingApiUrl)))).toContain("apiUrl");
});

test("an unreachable config.json is rejected at startup", async () => {
  expect(await rejectionOf(loadConfig(serving({}, 404)))).toContain("404");
});
