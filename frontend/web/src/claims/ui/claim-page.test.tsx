import { expect, test } from "bun:test";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { claimId, type ClaimsApi, createFakeClaimsApi } from "@/claims";

import { failWith } from "../../../test/api-failure";
import { renderClaims } from "../../../test/render-claims";

const CLAIM = {
  id: "claim-1",
  claimNumber: "CLM-2026-000007",
  state: "awaiting_review",
  policyholderName: "Pat Holder",
  openedBy: "upload",
  fields: [
    {
      field: "building_type",
      origin: "extraction",
      raw: "Residential single-family dwelling",
      normalised: "single_family",
      confidence: 0.899,
    },
    { field: "phone", origin: "extraction", raw: null, normalised: null, confidence: 0.31 },
    {
      field: "coverage_b.amount_claimed",
      origin: "extraction",
      raw: "$12,4?0.00",
      normalised: null,
      confidence: 0.42,
    },
    {
      field: "date_of_loss",
      origin: "form",
      raw: "2026-04-30",
      normalised: "2026-04-30",
      confidence: null,
    },
  ],
} as const;

function cells(name: RegExp): (string | null)[] {
  const row = screen.getByRole("row", { name });
  return within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

// The address holds the API's id, so a link works, while people see the number.
test("a Claim opens from the list under its number, with its id in the address", async () => {
  const router = renderClaims(createFakeClaimsApi({ claims: [CLAIM] }));

  fireEvent.click(await screen.findByRole("link", { name: "CLM-2026-000007" }));

  expect(await screen.findByRole("heading", { name: "CLM-2026-000007" })).toBeDefined();
  expect(router.state.location.search).toEqual({ open: claimId("claim-1") });
  fireEvent.click(screen.getByRole("link", { name: "My Claims" }));
  expect(await screen.findByRole("heading", { name: "My Claims" })).toBeDefined();
});

// An Adjuster has to tell a blank box from one that nobody could read, and see
// what was on the page either way.
test("a Claim shows what was written, what it was read as, and how surely", async () => {
  renderClaims(createFakeClaimsApi({ claims: [CLAIM] }), { url: "/?open=claim-1" });
  await screen.findByRole("heading", { name: "CLM-2026-000007" });

  expect(cells(/^Building type/u)).toEqual([
    "Residential single-family dwelling",
    "single family",
    "89 %",
  ]);
  expect(cells(/^Phone/u)).toEqual(["Not on the page", "Blank", "31 %"]);
  expect(cells(/^Contents: amount claimed/u)).toEqual(["$12,4?0.00", "Can't be read", "42 %"]);
  expect(cells(/^Date of loss/u)).toEqual(["2026-04-30", "2026-04-30", "Typed"]);
});

// Nobody should have to reload to find out that the fields have arrived.
test("the page of a Claim being extracted fills in by itself", async () => {
  const api = createFakeClaimsApi({ readsUntilExtracted: 2 });
  const { claim, grant } = await api.openClaimByUpload("key-1");
  await api.uploadDocument(grant, new File(["%PDF-"], "claim.pdf"), () => {});

  renderClaims(api, { url: `/?open=${claim.id}` });

  expect(await screen.findByText(/^Extracting the fields/u)).toBeDefined();
  expect(await screen.findByText("Awaiting Review")).toBeDefined();
  expect(screen.getAllByRole("row")).toHaveLength(22);
  expect(screen.queryByText(/^Extracting the fields/u)).toBeNull();
});

// A run that failed leaves its Claim in Extracting. Asking for ever would keep the
// database awake all night for a forgotten tab.
test("a Claim that stays in Extracting is asked for less and less, then no more", async () => {
  const fake = createFakeClaimsApi({ claims: [{ ...CLAIM, state: "extracting", fields: [] }] });
  let looks = 0;
  const counting: ClaimsApi = {
    ...fake,
    getClaim: (id) => {
      looks += 1;
      return fake.getClaim(id);
    },
  };

  renderClaims(counting, { url: "/?open=claim-1" });

  expect(await screen.findByText(/longer than it should/u, {}, { timeout: 4000 })).toBeDefined();
  const looksWhenOverdue = looks;
  await Bun.sleep(50);
  expect(looks).toBe(looksWhenOverdue);
});

// The API doesn't say whether a Claim is unknown or somebody else's, nor should
// the page. A mangled link is refused as a value, which reads the same.
test.each([{ kind: "NotFound" }, { kind: "InvalidInput", errors: [] }] as const)(
  "a link to a Claim that isn't theirs says so: %p",
  async (failure) => {
    renderClaims({ ...createFakeClaimsApi(), getClaim: failWith(failure) }, { url: "/?open=x" });

    expect((await screen.findByRole("alert")).textContent).toContain("isn't yours");
  },
);

// Losing the connection for a moment must not blank a page someone is reading.
test("a Claim stays on the screen if looking again fails", async () => {
  const fake = createFakeClaimsApi({ claims: [{ ...CLAIM, state: "extracting" }] });
  let looks = 0;
  renderClaims(
    {
      ...fake,
      getClaim: (id) => {
        looks += 1;
        return looks === 1 ? fake.getClaim(id) : failWith({ kind: "UpstreamFailed" })();
      },
    },
    { url: "/?open=claim-1" },
  );

  await waitFor(() => {
    expect(screen.getByRole("alert")).toBeDefined();
  });
  expect(screen.getByRole("heading", { name: "CLM-2026-000007" })).toBeDefined();
  expect(screen.getByRole("row", { name: /^Phone/u })).toBeDefined();
});
