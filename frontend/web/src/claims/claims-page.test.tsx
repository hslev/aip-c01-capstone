import { expect, test } from "bun:test";
import { screen } from "@testing-library/react";

import { createFakeApi } from "@/shared/api";
import { renderWithApi } from "../../test/render";

import { ClaimsPage } from "./claims-page";

// Sample component test: the page reads claims through the injected fake api,
// so the same fake can back the Playwright journeys and demo mode.
test("claims page lists the claims the api returns", async () => {
  const api = createFakeApi({
    claims: [{ id: "claim-1", summary: "Water damage to the ground floor." }],
  });

  renderWithApi(<ClaimsPage />, { api });

  expect(await screen.findByText("Water damage to the ground floor.")).toBeDefined();
});
