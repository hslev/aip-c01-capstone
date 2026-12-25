import { expect, test } from "bun:test";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { claimId, type ClaimsApi, createFakeClaimsApi, type FakeClaim } from "@/claims";

import { failWith } from "../../../test/api-failure";
import { renderClaims } from "../../../test/render-claims";

const CLAIM: FakeClaim = {
  id: "claim-1",
  claimNumber: "CLM-2026-000007",
  state: "awaiting_review",
  policyholderName: "Pat Holder",
};

// The address holds the API's id, so a link works, while people see the number.
test("a Claim opens from the list under its number, with its id in the address", async () => {
  const router = renderClaims(createFakeClaimsApi({ claims: [CLAIM] }));

  fireEvent.click(await screen.findByRole("link", { name: "CLM-2026-000007" }));

  expect(await screen.findByRole("heading", { name: "CLM-2026-000007" })).toBeDefined();
  expect(router.state.location.search).toEqual({ open: claimId("claim-1") });
  fireEvent.click(screen.getByRole("link", { name: "My Claims" }));
  expect(await screen.findByRole("heading", { name: "My Claims" })).toBeDefined();
});

// Nothing to review yet, but the Adjuster can check what they typed.
test("a Claim opened by form shows its typed details", async () => {
  const typed = { origin: "form", confidence: null, boxes: [] } as const;
  const claim: FakeClaim = {
    ...CLAIM,
    state: "opened",
    fields: [
      { ...typed, field: "property_state", raw: "FL", normalised: "FL" },
      { ...typed, field: "date_of_loss", raw: "2026-04-30", normalised: "2026-04-30" },
    ],
  };
  renderClaims(createFakeClaimsApi({ claims: [claim] }), { url: "/?open=claim-1" });

  expect(await screen.findByRole("row", { name: "Property state Florida" })).toBeDefined();
  expect(screen.getByRole("row", { name: "Date of loss 2026-04-30" })).toBeDefined();
});

// Better known before the document is sent than after its fields have been checked. The
// other Claim may be a colleague's, so there is a name to ask and no link.
test("an Opened Claim names its Likely Duplicate and who opened it", async () => {
  const claim: FakeClaim = {
    ...CLAIM,
    state: "opened",
    likelyDuplicate: { claimNumber: "CLM-2026-000003", opener: "Sam Ortiz" },
  };
  renderClaims(createFakeClaimsApi({ claims: [claim] }), { url: "/?open=claim-1" });

  const hint = await screen.findByText(/CLM-2026-000003, opened by Sam Ortiz/u);

  expect(hint.textContent).toStartWith("Likely Duplicate:");
  expect(screen.queryByRole("link", { name: /CLM-2026-000003/u })).toBeNull();
});

// Nobody should have to reload to find out that the fields have arrived.
test("the page of a Claim being extracted fills in by itself", async () => {
  const api = createFakeClaimsApi({ readMs: 50 });
  const { claim, grant } = await api.openClaimByUpload("key-1");
  await api.uploadDocument(grant, new File(["%PDF-"], "claim.pdf"), () => {});

  renderClaims(api, { url: `/?open=${claim.id}` });

  expect(await screen.findByText(/^Extracting the fields/u)).toBeDefined();
  expect(await screen.findByText("Awaiting Review")).toBeDefined();
  expect(screen.getByRole("button", { name: "All (21)" })).toBeDefined();
  expect(screen.queryByText(/^Extracting the fields/u)).toBeNull();
});

// One Claim being extracted, whose api counts how often it is asked and lets the test
// say that something changed.
function watchedClaim() {
  const fake = createFakeClaimsApi({ claims: [{ ...CLAIM, state: "extracting", fields: [] }] });
  const listeners = new Set<() => void>();
  const seen = { looks: 0, listeners };
  const api: ClaimsApi = {
    ...fake,
    getClaim: (id) => {
      seen.looks += 1;
      return fake.getClaim(id);
    },
    onClaimsChanged: (onNews) => {
      listeners.add(onNews);
      return () => {
        listeners.delete(onNews);
      };
    },
  };
  return { api, seen };
}

// Every look keeps the database awake, so a forgotten tab must not go on looking.
test("a Claim is asked for again only when there is news", async () => {
  const { api, seen } = watchedClaim();
  renderClaims(api, { url: "/?open=claim-1" });
  expect(await screen.findByText(/^Extracting the fields/u)).toBeDefined();
  await waitFor(() => {
    expect(seen.listeners.size).toBe(1);
  });
  await Bun.sleep(50);
  expect(seen.looks).toBe(1);

  for (const onNews of seen.listeners) {
    onNews();
  }

  await waitFor(() => {
    expect(seen.looks).toBe(2);
  });
});

// A message can get lost, so whoever comes back to the tab sees the Claim as it is.
test("a Claim is asked for again when somebody comes back to the tab", async () => {
  const { api, seen } = watchedClaim();
  renderClaims(api, { url: "/?open=claim-1" });
  expect(await screen.findByText(/^Extracting the fields/u)).toBeDefined();

  document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));

  await waitFor(() => {
    expect(seen.looks).toBe(2);
  });
});

// The server refuses other roles, and trying again wouldn't help them.
test("a user who isn't an Adjuster doesn't listen for news", async () => {
  const { api, seen } = watchedClaim();
  renderClaims({ ...api, listClaims: failWith({ kind: "Forbidden" }) });

  expect(await screen.findByRole("alert")).toBeDefined();
  expect(seen.listeners.size).toBe(0);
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
  const fields = [
    {
      field: "property_state",
      origin: "form",
      raw: "FL",
      normalised: "FL",
      confidence: null,
      boxes: [],
    },
  ] as const;
  const fake = createFakeClaimsApi({ claims: [{ ...CLAIM, state: "extracting", fields }] });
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

  await screen.findByRole("row", { name: /^Property state/u });
  document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
  await waitFor(() => {
    expect(screen.getByRole("alert")).toBeDefined();
  });
  expect(screen.getByRole("heading", { name: "CLM-2026-000007" })).toBeDefined();
  expect(screen.getByRole("row", { name: /^Property state/u })).toBeDefined();
});
