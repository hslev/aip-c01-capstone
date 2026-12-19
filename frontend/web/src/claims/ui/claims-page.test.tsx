import { expect, test } from "bun:test";
import { screen } from "@testing-library/react";

import { ClaimsApiProvider, ClaimsPage, createFakeClaimsApi } from "@/claims";

import { renderWithQueryClient } from "../../../test/render";

// Sample component test, through the feature's interface: the page reads
// claims through the injected fake api, so the same fake can back the
// Playwright journeys and demo mode.
test("claims page lists the claims the api returns", async () => {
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
