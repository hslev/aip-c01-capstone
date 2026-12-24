import { expect, test } from "bun:test";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { type ClaimsApi, createFakeClaimsApi } from "@/claims";

import { failWith } from "../../../test/api-failure";
import { renderWithRetries } from "../../../test/render";
import { renderClaims } from "../../../test/render-claims";

// Through the feature's interface: the page works against the injected fake api,
// so the same fake can back the Playwright journeys and demo mode.
function renderPage(api: ClaimsApi): void {
  renderClaims(api);
}

const REVIEWED = {
  id: "claim-1",
  claimNumber: "CLM-2026-000007",
  state: "awaiting_review",
  policyholderName: "Pat Holder",
} as const;

async function openDialog(): Promise<HTMLElement> {
  fireEvent.click(await screen.findByRole("button", { name: "New Claim" }));
  return screen.findByRole("dialog", { name: "New Claim" });
}

function typeDetails(dialog: HTMLElement, policyNumber = "FL12345678"): void {
  const form = within(dialog);
  fireEvent.change(form.getByLabelText("Policy number"), { target: { value: policyNumber } });
  fireEvent.change(form.getByLabelText("Date of loss"), { target: { value: "2026-04-30" } });
  fireEvent.change(form.getByLabelText("Region"), { target: { value: "FL" } });
}

function submit(dialog: HTMLElement): void {
  fireEvent.click(within(dialog).getByRole("button", { name: "Open Claim" }));
}

// What an Adjuster needs to pick the next Claim to work on.
test("My Claims shows each Claim's number, policyholder and lifecycle state", async () => {
  renderPage(createFakeClaimsApi({ claims: [REVIEWED] }));

  const row = await screen.findByRole("row", { name: /CLM-2026-000007/u });

  expect(within(row).getByText("Pat Holder")).toBeDefined();
  expect(within(row).getByText("Awaiting Review")).toBeDefined();
});

// So a possible duplicate is seen before anybody opens the Claim.
test("My Claims names the Likely Duplicate of a Claim that has one", async () => {
  const likelyDuplicate = { claimNumber: "CLM-2026-000003", opener: "Sam Ortiz" };
  const other = { ...REVIEWED, id: "claim-2", claimNumber: "CLM-2026-000008" };
  renderPage(createFakeClaimsApi({ claims: [other, { ...REVIEWED, likelyDuplicate }] }));

  const row = await screen.findByRole("row", { name: /CLM-2026-000007/u });

  expect(within(row).getByText("Likely Duplicate of CLM-2026-000003")).toBeDefined();
  expect(screen.getAllByText(/^Likely Duplicate/u)).toHaveLength(1);
});

// Where a new Adjuster lands after signing in: a bare heading would look like a
// page that failed to load.
test("My Claims says so when there are none", async () => {
  renderPage(createFakeClaimsApi());

  expect(await screen.findByText("You have no claims yet.")).toBeDefined();
  expect(screen.getByRole("heading", { name: "My Claims" })).toBeDefined();
});

// The API pages the list, so older Claims must stay reachable.
test("older Claims load on request", async () => {
  const older = { ...REVIEWED, id: "claim-0", claimNumber: "CLM-2026-000006" };
  renderPage(createFakeClaimsApi({ claims: [REVIEWED, older], pageSize: 1 }));

  fireEvent.click(await screen.findByRole("button", { name: "Show older Claims" }));

  expect(await screen.findByText("CLM-2026-000006")).toBeDefined();
  expect(screen.getByText("CLM-2026-000007")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Show older Claims" })).toBeNull();
});

// Staff in another role can sign in too. They need to know it's their role, not
// a fault, and get no button that can only fail.
test("a user who isn't an Adjuster is told so", async () => {
  renderPage({ ...createFakeClaimsApi(), listClaims: failWith({ kind: "Forbidden" }) });

  expect((await screen.findByRole("alert")).textContent).toContain("Only Adjusters");
  expect(screen.queryByRole("button", { name: "New Claim" })).toBeNull();
  expect(screen.queryByText("You have no claims yet.")).toBeNull();
});

// Each cause has its own way out, so one shared "something went wrong" won't do.
test("a failed list says what the Adjuster can do about it", async () => {
  renderPage({ ...createFakeClaimsApi(), listClaims: failWith({ kind: "SignedOut" }) });

  expect((await screen.findByRole("alert")).textContent).toContain("sign in again");
});

// The slice's main path: the new Claim shows up without a reload.
test("an Adjuster opens a Claim from its details and finds it in My Claims", async () => {
  renderPage(createFakeClaimsApi());
  const dialog = await openDialog();
  typeDetails(dialog);

  submit(dialog);

  const row = await screen.findByRole("row", { name: /CLM-\d{4}-000001/u });
  expect(within(row).getByText("Opened")).toBeDefined();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByText(/CLM-\d{4}-000001 is open/u).tagName).toBe("OUTPUT");
});

// Checked in the browser by the API's own rules, so typos cost no round trip.
test("details that can't be right are explained at their fields", async () => {
  renderPage(createFakeClaimsApi());
  const dialog = await openDialog();
  typeDetails(dialog, "12345");

  submit(dialog);

  const policyNumber = await within(dialog).findByLabelText("Policy number");
  await waitFor(() => {
    expect(policyNumber.getAttribute("aria-invalid")).toBe("true");
  });
  expect(within(dialog).getByText(/two letters and eight digits/u)).toBeDefined();
  expect(within(dialog).getByLabelText("Region").getAttribute("aria-invalid")).toBe("false");
  expect(document.activeElement).toBe(policyNumber);
});

// The server has the last word, for example when its rules are newer.
test("a field the server refuses is explained at that field", async () => {
  const errors = [{ path: "/date_of_loss", code: "invalid" }];
  renderPage({
    ...createFakeClaimsApi(),
    openClaimByForm: failWith({ kind: "InvalidInput", errors }),
  });
  const dialog = await openDialog();
  typeDetails(dialog);

  submit(dialog);

  await waitFor(() => {
    expect(within(dialog).getByLabelText("Date of loss").getAttribute("aria-invalid")).toBe("true");
  });
});

// A retry after a lost answer must not open a second Claim, but other details
// are another Claim, which the API refuses under a used key.
test("submitting again keeps the idempotency key only for the same details", async () => {
  const keys: string[] = [];
  renderPage({
    ...createFakeClaimsApi(),
    openClaimByForm: (_details, key) => {
      keys.push(key);
      return failWith({ kind: "UpstreamFailed" })();
    },
  });
  const dialog = await openDialog();

  for (const policyNumber of ["FL12345678", "FL12345678", "FL87654321"]) {
    typeDetails(dialog, policyNumber);
    const sent = keys.length;
    submit(dialog);
    // oxlint-disable-next-line no-await-in-loop -- each attempt follows the last one's failure (expires 2027-12-31)
    await waitFor(() => {
      expect(keys).toHaveLength(sent + 1);
      expect(within(dialog).getByRole("alert")).toBeDefined();
      expect(within(dialog).getByRole("button", { name: "Open Claim" })).toHaveProperty(
        "disabled",
        false,
      );
    });
  }

  expect(keys[1]).toBe(keys[0]);
  expect(keys[2]).not.toBe(keys[0]);
});

// The database sleeps when idle, so the day's first Adjuster would otherwise
// meet an error page every morning.
test("a list that isn't available yet is asked for again by itself", async () => {
  const fake = createFakeClaimsApi({ claims: [REVIEWED] });
  let calls = 0;
  const waking: ClaimsApi = {
    ...fake,
    listClaims: (cursor) => {
      calls += 1;
      return calls < 3 ? failWith({ kind: "Unavailable" })() : fake.listClaims(cursor);
    },
  };

  renderClaims(waking, { renderUi: renderWithRetries });

  expect(await screen.findByText(/waking up/u)).toBeDefined();
  expect(await screen.findByText("CLM-2026-000007")).toBeDefined();
  expect(screen.queryByText(/waking up/u)).toBeNull();
});
