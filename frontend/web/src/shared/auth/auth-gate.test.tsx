import { expect, test } from "bun:test";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import {
  type AuthApi,
  AuthApiProvider,
  AuthGate,
  createFakeAuthApi,
  UserMenu,
} from "@/shared/auth";

import { renderWithQueryClient } from "../../../test/render";

function renderGate(api: AuthApi) {
  return renderWithQueryClient(
    <AuthApiProvider api={api}>
      <AuthGate>
        <UserMenu />
        <p>staff only</p>
      </AuthGate>
    </AuthApiProvider>,
  );
}

// The app behind the gate must never render, not even briefly, for a stranger.
test("a signed-out visitor gets the sign-in page instead of the app", async () => {
  renderGate(createFakeAuthApi({ user: { displayName: "Ada Adjuster" }, signedIn: false }));

  expect(await screen.findByRole("button", { name: "Sign in" })).toBeDefined();
  expect(screen.queryByText("staff only")).toBeNull();
});

// Signing in opens the app and says who is signed in, so staff sharing a
// machine notice a colleague's session.
test("a visitor who signs in reaches the app under their own name", async () => {
  renderGate(createFakeAuthApi({ user: { displayName: "Ada Adjuster" }, signedIn: false }));

  fireEvent.click(await screen.findByRole("button", { name: "Sign in" }));

  expect(await screen.findByText("staff only")).toBeDefined();
  expect(screen.getByText("Ada Adjuster")).toBeDefined();
});

// Signing out ends on the sign-in page: an automatic redirect to sign-in would
// make it look as if signing out did nothing.
test("a signed-in user who signs out is back on the sign-in page", async () => {
  renderGate(createFakeAuthApi({ user: { displayName: "Ada Adjuster" }, signedIn: true }));

  fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));

  expect(await screen.findByRole("button", { name: "Sign in" })).toBeDefined();
  await waitFor(() => {
    expect(screen.queryByText("staff only")).toBeNull();
  });
});

// A session check that fails (Cognito unreachable during a token refresh) must
// neither open the app nor claim that the user is signed out.
test("a failed session check shows an error and keeps the app closed", async () => {
  renderGate({
    ...createFakeAuthApi({ user: { displayName: "Ada Adjuster" }, signedIn: true }),
    currentUser: () => Promise.reject(new Error("network down")),
  });

  expect(await screen.findByRole("alert")).toBeDefined();
  expect(screen.queryByText("staff only")).toBeNull();
  expect(screen.queryByRole("button", { name: "Sign in" })).toBeNull();
});

// Without a message, a sign-in that can't start looks like a dead button.
test("a sign-in that can't start says so", async () => {
  renderGate({
    ...createFakeAuthApi({ user: { displayName: "Ada Adjuster" }, signedIn: false }),
    signIn: () => Promise.reject(new Error("no crypto")),
  });

  fireEvent.click(await screen.findByRole("button", { name: "Sign in" }));

  expect(await screen.findByRole("alert")).toBeDefined();
});
