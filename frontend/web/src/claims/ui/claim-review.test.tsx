import { expect, test } from "bun:test";
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";

import {
  claimId,
  type ClaimsApi,
  createFakeClaimsApi,
  type FakeClaim,
  type ReviewSubmission,
} from "@/claims";

import { failWith } from "../../../test/api-failure";
import { renderClaims } from "../../../test/render-claims";

// The fake's made-up document has 21 fields, of which three need a look: a phone
// number and an e-mail address read badly, and an amount nobody can read.
const CLAIM: FakeClaim = {
  id: "claim-1",
  claimNumber: "CLM-2026-000007",
  state: "awaiting_review",
  policyholderName: "Marisol Vance",
};

async function openReview(claim: FakeClaim = CLAIM, overrides: Partial<ClaimsApi> = {}) {
  const fake = createFakeClaimsApi({ claims: [claim] });
  const submitted: ReviewSubmission[] = [];
  const api: ClaimsApi = {
    ...fake,
    submitReview: (id, review) => {
      submitted.push(review);
      return fake.submitReview(id, review);
    },
    ...overrides,
  };
  const router = renderClaims(api, { url: "/?open=claim-1" });
  await screen.findByRole("button", { name: "Submit review" });
  return { submitted, fake, router };
}

function rowNames(): (string | null)[] {
  return screen
    .getAllByRole("rowheader")
    .map((cell) => within(cell).getByRole("button").textContent);
}

function click(name: string | RegExp): void {
  fireEvent.click(screen.getByRole("button", { name }));
}

function correct(field: string, value: string): void {
  fireEvent.change(screen.getByLabelText(field), { target: { value } });
}

// Eighteen fields were read well. Showing them all first would hide the three that
// need a person.
test("a Review opens on the fields that need attention, and says why they do", async () => {
  await openReview();

  expect(rowNames()).toEqual(["Phone", "Email", "Contents: amount claimed"]);
  const amount = screen.getByRole("row", { name: /^Contents: amount claimed/u });
  expect(within(amount).getByText("$12,4?0.00")).toBeDefined();
  expect(within(amount).getByText(/can't be read/iu)).toBeDefined();
  expect(within(amount).getByText("42 %")).toBeDefined();
  expect(screen.getByLabelText("Contents: amount claimed")).toHaveProperty("value", "");

  click("All (21)");

  expect(rowNames()).toHaveLength(21);
  expect(screen.getByLabelText("Date of loss")).toHaveProperty("value", "2026-09-28");
});

// The second cell of a field's row.
function asWritten(field: string): string | null | undefined {
  const row = screen.getByRole("row", { name: new RegExp(`^${field}`, "u") });
  return within(row).getAllByRole("cell")[0]?.textContent;
}

// It is there to be compared with the page, so our own name for a code would mislead.
// A signature has no text: its `true` is the reader's answer, not the page's.
test("As written gives the text of the document, and a signature in words", async () => {
  await openReview();
  click("All (21)");

  expect(asWritten("Property state")).toBe("FL");
  expect(asWritten("Building type")).toBe("Residential single-family dwelling");
  expect(asWritten("Phone")).toBe("Not on the page");
  expect(asWritten("Signature present")).toBe("Yes");
});

const CERTAIN = { origin: "extraction", confidence: 0.8, boxes: [] } as const;

// The rules for Needs attention, one field each, with one just good enough.
test("a low confidence, a required blank and a contradiction need attention", async () => {
  await openReview({
    ...CLAIM,
    fields: [
      { ...CERTAIN, field: "policy_number", raw: null, normalised: null },
      { ...CERTAIN, field: "property_city", raw: "Tampa", normalised: "Tampa" },
      { ...CERTAIN, field: "email", raw: "a@b.co", normalised: "a@b.co", confidence: 0.799 },
      { ...CERTAIN, field: "net_amount_claimed", raw: "$5.00", normalised: "5.00" },
      { ...CERTAIN, field: "date_signed", raw: null, normalised: null },
    ],
    warnings: [{ check: "net_amount_mismatch", fields: ["net_amount_claimed"] }],
  });

  expect(rowNames()).toEqual([
    "Policy number",
    "Policyholder",
    "Property state",
    "Email",
    "Date of loss",
    "Net amount claimed",
  ]);
  expect(screen.getByText(/isn't the sum/u)).toBeDefined();
});

// The page counts the days itself. The date of loss may be one that somebody typed: the
// API falls back on it too.
test("a flawed sworn statement is said in words, and its fields need a look", async () => {
  await openReview({
    ...CLAIM,
    fields: [
      { ...CERTAIN, field: "date_of_loss", raw: "smudged", normalised: null },
      {
        field: "date_of_loss",
        origin: "form",
        raw: "2026-08-06",
        normalised: "2026-08-06",
        confidence: null,
        boxes: [],
      },
      { ...CERTAIN, field: "signature_present", raw: "false", normalised: "false" },
      { ...CERTAIN, field: "date_signed", raw: "10/19/2026", normalised: "2026-10-19" },
    ],
    warnings: [
      { check: "signed_late", fields: ["date_signed", "date_of_loss"] },
      { check: "unsigned", fields: ["signature_present"] },
      { check: "undated", fields: ["date_signed"] },
    ],
  });

  const said = screen.getAllByRole("listitem").map(({ textContent }) => textContent);
  // The breadcrumbs are list items too.
  expect(said.slice(-3)).toEqual([
    "Signed 74 days after the loss. The Policy allows 60 unless FEMA extended the deadline.",
    "No signature found. The Policy requires a signed, sworn statement.",
    "No signing date, so the 60-day deadline can't be checked.",
  ]);
  const signature = screen.getByRole("row", { name: /^Signature present/u });
  expect(within(signature).getByText("See the warning above")).toBeDefined();
  expect(within(signature).queryByText(/doesn't fit/iu)).toBeNull();
  // They guide; they don't stop the Review.
  expect(screen.getByRole("button", { name: "Submit review" })).toHaveProperty("disabled", false);
});

test("the unflagged fields are accepted at once, and the button goes when none is left", async () => {
  await openReview();
  expect(screen.getByText(/^0 of 21 reviewed/u)).toBeDefined();

  click("Accept 18 unflagged");

  expect(screen.getByText(/^18 of 21 reviewed/u)).toBeDefined();
  expect(screen.queryByRole("button", { name: /unflagged/u })).toBeNull();
  // The three that need a look are still open.
  expect(screen.getByRole("button", { name: "Accept Phone" })).toBeDefined();
});

test("a decision can be taken back", async () => {
  await openReview();

  click("Accept Email");
  correct("Phone", "239 555 0101");
  expect(screen.getByText(/^2 of 21 reviewed/u)).toBeDefined();
  click("Undo Email");
  click("Undo Phone");

  expect(screen.getByText(/^0 of 21 reviewed/u)).toBeDefined();
  expect(screen.getByLabelText("Phone")).toHaveProperty("value", "");
});

// The slice's main path: the Adjuster's words go to the API as typed, and both the
// original and the final value stay on the Claim.
test("a complete Review is submitted, and the Claim shows both values", async () => {
  const { submitted, router } = await openReview();
  click("Accept 18 unflagged");
  click("Accept Phone");
  click("Accept Email");
  correct("Contents: amount claimed", "12,480.00");

  click("Submit review");

  await waitFor(() => {
    expect(submitted).toHaveLength(1);
  });
  expect(Object.keys(submitted[0]?.decisions ?? {})).toHaveLength(21);
  expect(submitted[0]?.decisions.email).toEqual({ decision: "accept" });
  expect(submitted[0]?.decisions["coverage_b.amount_claimed"]).toEqual({
    decision: "correct",
    value: "12,480.00",
  });
  await router.navigate({ to: "/", search: { open: claimId("claim-1") } });
  const row = await screen.findByRole("row", { name: /^Contents: amount claimed/u });
  expect(within(row).getByText("12,480.00")).toBeDefined();
  expect(within(row).getByText("$12,4?0.00")).toBeDefined();
  expect(screen.getByText("Reviewed")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Submit review" })).toBeNull();
});

// The message a screen reader reads out with the field.
function described(field: string): string | null | undefined {
  const id = screen.getByLabelText(field).getAttribute("aria-describedby");
  return id === null ? null : document.querySelector(`[id="${id}"]`)?.textContent;
}

// Hiding a refused field behind the filter would leave the Adjuster guessing.
test("a refused Review explains itself at exactly the fields in the way", async () => {
  await openReview();
  click("Accept Phone");
  click("Accept Email");
  correct("Contents: amount claimed", "a lot");
  click("All (21)");
  click("Accept 18 unflagged");
  correct("Policy number", " ");
  click("Undo Occupancy");
  click("Needs attention (3)");

  click("Submit review");

  const policyNumber = await screen.findByLabelText("Policy number");
  expect(described("Policy number")).toMatch(/can't be blank/u);
  expect(described("Occupancy")).toMatch(/Accept or correct/u);
  expect(described("Contents: amount claimed")).toMatch(/12,480\.00/u);
  expect(screen.getByLabelText("Phone").getAttribute("aria-invalid")).toBe("false");
  expect(document.activeElement).toBe(policyNumber);

  // Whatever is changed is no longer the value that was refused.
  correct("Policy number", "FL90417263");
  expect(screen.getByLabelText("Policy number").getAttribute("aria-invalid")).toBe("false");
  expect(described("Occupancy")).toMatch(/Accept or correct/u);
});

// Everything the document would have given has to come from the Adjuster, who must
// know why, and can still submit.
test("a Claim whose document couldn't be read says why, and is reviewed by hand", async () => {
  const { router } = await openReview({
    ...CLAIM,
    fields: [],
    extractionFailure: "too_many_pages",
  });

  expect(screen.getByText(/more than 5 pages/u)).toBeDefined();
  // Nobody looked at the page, so nobody can say what isn't on it.
  expect(asWritten("Policy number")).toBe("Not read");
  expect(rowNames()).toEqual([
    "Policy number",
    "Policyholder",
    "Property state",
    "Date of loss",
    "Net amount claimed",
  ]);
  click("Accept 16 unflagged");
  correct("Policy number", "FL90417263");
  correct("Policyholder", "Marisol Vance");
  correct("Property state", "FL");
  correct("Date of loss", "09/28/2026");
  correct("Net amount claimed", "60790.55");
  click("Submit review");

  expect(await screen.findByText("Reviewed")).toBeDefined();
  await router.navigate({ to: "/", search: { open: claimId("claim-1") } });
  expect(await screen.findAllByText("Not read")).toHaveLength(21);
  expect(screen.queryByText("Not on the page")).toBeNull();
});

// The Adjuster can't mend it and needn't, so it asks for nothing and blocks nothing.
test("a Claim without a redacted copy says so, and only then", async () => {
  await openReview({ ...CLAIM, hasRedactionFailed: true });

  expect(screen.getByText(/no redacted copy/iu)).toBeDefined();
  cleanup();

  await openReview(CLAIM);
  expect(screen.queryByText(/redacted copy/iu)).toBeNull();
});

// The answer got lost on its way back and the browser asked again. The Review
// stands, so an error would be wrong.
test("a Review that had already arrived counts as submitted", async () => {
  const fake = createFakeClaimsApi({ claims: [CLAIM] });
  await openReview(CLAIM, {
    getClaim: fake.getClaim,
    listClaims: fake.listClaims,
    submitReview: async (id, review) => {
      await fake.submitReview(id, review);
      return fake.submitReview(id, review);
    },
  });
  click("Accept 18 unflagged");
  click("Accept Phone");
  click("Accept Email");
  click("Accept Contents: amount claimed");

  click("Submit review");

  expect(await screen.findByText("Reviewed")).toBeDefined();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a Review that can't be sent stays as it is, with the reason", async () => {
  await openReview(CLAIM, { submitReview: failWith({ kind: "UpstreamFailed" }) });
  click("Accept Phone");

  click("Submit review");

  expect((await screen.findByRole("alert")).textContent).toContain("Something went wrong");
  expect(screen.getByText(/^1 of 21 reviewed/u)).toBeDefined();
});

// The point of the table: no hunting through a PDF for the place.
test("clicking a field shows where it stands in the document", async () => {
  const drawn: { page: number; top: number; marks: number }[] = [];
  await openReview(CLAIM, {
    getDocument: () =>
      Promise.resolve({
        pageCount: 2,
        draw: (_canvas, area, { marks = [] } = {}) => {
          drawn.push({ page: area.page, top: area.top, marks: marks.length });
          return Promise.resolve();
        },
      }),
  });

  click("Email");

  expect(await screen.findByRole("figure", { name: "Email on page 1" })).toBeDefined();
  await waitFor(() => {
    expect(drawn).toHaveLength(1);
  });
  expect(drawn[0]).toMatchObject({ page: 1, marks: 1 });
  expect(drawn[0]?.top).toBeGreaterThan(0);

  // Nothing was found for the phone, so there is a page to look through instead.
  click("Phone");
  expect(await screen.findByRole("figure", { name: "Page 1 of 2" })).toBeDefined();
  click("Next page");
  expect(await screen.findByRole("figure", { name: "Page 2 of 2" })).toBeDefined();
  click("Close the document");
  expect(screen.queryByRole("figure")).toBeNull();
});

test("a document that can't be shown leaves the Review usable", async () => {
  await openReview(CLAIM, { getDocument: failWith({ kind: "InvalidInput", errors: [] }) });

  click("Email");

  expect(await screen.findByText(/document can't be shown/iu)).toBeDefined();
  expect(screen.getByRole("button", { name: "Submit review" })).toBeDefined();
});

const TYPED = { origin: "form", confidence: null, boxes: [] } as const;

// Only a person can tell which of the two is right, so neither may win in silence.
test("a field where form and document disagree shows both and needs attention", async () => {
  const { submitted } = await openReview({
    ...CLAIM,
    fields: [
      { ...TYPED, field: "policy_number", raw: "FL11111111", normalised: "FL11111111" },
      { ...CERTAIN, field: "policy_number", raw: "FL90417263", normalised: "FL90417263" },
      // The same day, written in two ways.
      { ...TYPED, field: "date_of_loss", raw: "2026-09-28", normalised: "2026-09-28" },
      { ...CERTAIN, field: "date_of_loss", raw: "09/28/2026", normalised: "2026-09-28" },
    ],
  });

  expect(rowNames()).not.toContain("Date of loss");
  const row = screen.getByRole("row", { name: /^Policy number/u });
  expect(within(row).getByText("FL90417263")).toBeDefined();
  expect(within(row).getByText("Typed: FL11111111")).toBeDefined();
  expect(within(row).getByText(/Differs from what was typed/u)).toBeDefined();
  // What accepting would take.
  expect(screen.getByLabelText("Policy number")).toHaveProperty("value", "FL90417263");

  click("Keep the typed Policy number");

  expect(screen.getByLabelText("Policy number")).toHaveProperty("value", "FL11111111");
  expect(within(row).getByText(/Corrected/u)).toBeDefined();
  click("Submit review");
  await waitFor(() => {
    expect(submitted).toHaveLength(1);
  });
  expect(submitted[0]?.decisions.policy_number).toEqual({
    decision: "correct",
    value: "FL11111111",
  });
});

// It may be somebody else's Claim, so its number and opener are all there is: no link.
test("a Likely Duplicate has to be checked before the Review is submitted", async () => {
  const { submitted } = await openReview({
    ...CLAIM,
    likelyDuplicate: { claimNumber: "CLM-2026-000003", opener: "Robin Reyes" },
  });
  const submit = screen.getByRole("button", { name: "Submit review" });

  expect(screen.getByText(/CLM-2026-000003, opened by Robin Reyes/u)).toBeDefined();
  expect(screen.queryByRole("link", { name: /000003/u })).toBeNull();
  expect(submit).toHaveProperty("disabled", true);

  fireEvent.click(screen.getByRole("checkbox", { name: /isn't a duplicate/u }));

  expect(submit).toHaveProperty("disabled", false);
  click("Accept 18 unflagged");
  click("Accept Phone");
  click("Accept Email");
  click("Accept Contents: amount claimed");
  click("Submit review");
  expect(await screen.findByText("Reviewed")).toBeDefined();
  expect(submitted[0]?.isDuplicateAcknowledged).toBe(true);
});
