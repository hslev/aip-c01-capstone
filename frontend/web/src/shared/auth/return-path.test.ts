import { beforeEach, expect, test } from "bun:test";

import { createReturnPath } from "./return-path";

const ORIGIN = "https://site.example";

beforeEach(() => {
  sessionStorage.clear();
});

function returnPath() {
  return createReturnPath({ origin: ORIGIN, storage: sessionStorage });
}

// A link to a Claim leads there, also for whoever has to sign in first.
test("a sign-in ends where it began, once", () => {
  returnPath().remember(new URL("/portfolio?open=claim-1&tab=2", ORIGIN));

  expect(returnPath().take()).toBe("/portfolio?open=claim-1&tab=2");
  expect(returnPath().take()).toBeNull();
});

// Cognito comes back to "/?code=…". Neither the code nor the state may be written down.
test.each(["code=one-time-code&state=abc", "error=access_denied&state=abc"])(
  "a sign-in that failed on its way back is not a place to return to: %p",
  (query) => {
    returnPath().remember(new URL("/portfolio", ORIGIN));

    returnPath().remember(new URL(`/?${query}`, ORIGIN));

    expect(JSON.stringify(sessionStorage)).not.toMatch(/one-time-code|access_denied|state/u);
    // The place it was to end at still counts for the next try.
    expect(returnPath().take()).toBe("/portfolio");
  },
);

// Whoever can write the storage must not be able to send staff to another site.
test.each([
  "https://evil.example/",
  "https://site.example/portfolio",
  "//evil.example/",
  "/\\evil.example/",
  "\\\\evil.example/",
  "/\t/evil.example/",
  "/.//evil.example/",
  "/x/..//evil.example/",
  "javascript:alert(1)",
  "data:text/html,hi",
  "portfolio",
  "",
  "/?code=one-time-code&state=abc",
])("only a path on this site is returned to: %p", (stored) => {
  returnPath().remember(new URL("/portfolio", ORIGIN));
  const [key] = Object.keys(sessionStorage);
  sessionStorage.setItem(key ?? "", stored);

  expect(returnPath().take()).toBeNull();
});
