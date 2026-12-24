import { expect, test } from "bun:test";
import { screen } from "@testing-library/react";

import { ClaimsApiProvider, ClaimsPage, createFakeClaimsApi } from "@/claims";

import { renderWithQueryClient } from "../../../test/render";

// Through the feature's interface: the page reads claims through the injected
// fake api, so the same fake can back the Playwright journeys and demo mode.
test("My Claims lists the claims the api returns", async () => {
  const api = createFakeClaimsApi({
    claims: [{ id: "claim-1", summary: "Water damage to the ground floor." }],
  });

  renderWithQueryClient(
    <ClaimsApiProvider api={api}>
      <ClaimsPage />
    </ClaimsApiProvider>,
  );

  expect(await screen.findByText("Water damage to the ground floor.")).toBeDefined();
});

// Where a new Adjuster lands after signing in: a bare heading would look like a
// page that failed to load.
test("My Claims says so when there are none", async () => {
  renderWithQueryClient(
    <ClaimsApiProvider api={createFakeClaimsApi()}>
      <ClaimsPage />
    </ClaimsApiProvider>,
  );

  expect(await screen.findByText("You have no claims yet.")).toBeDefined();
  expect(screen.getByRole("heading", { name: "My Claims" })).toBeDefined();
});
