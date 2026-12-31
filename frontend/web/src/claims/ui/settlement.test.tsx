import { expect, test } from "bun:test";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import {
  claimId,
  type ClaimsApi,
  createFakeClaimsApi,
  type FakeClaim,
  type Settlement,
} from "@/claims";

import { failWith } from "../../../test/api-failure";
import { renderClaims } from "../../../test/render-claims";

const ID = claimId("claim-1");
const REVIEWED: FakeClaim = {
  id: "claim-1",
  claimNumber: "CLM-2026-000007",
  state: "reviewed",
  policyholderName: "Pat Holder",
  reviewed: [
    { field: "building_type", decision: "accept", value: "single_family" },
    { field: "occupancy", decision: "correct", value: null },
    { field: "coverage_a.amount_of_coverage", decision: "accept", value: "200000.00" },
    { field: "coverage_a.deductible", decision: "accept", value: null },
  ],
};
const BLANK_FACTS: Settlement["sheet"]["facts"] = {
  full_replacement_cost_cents: null,
  below_floor_limits: "unknown",
  coverage_a_limit_cents: null,
  coverage_a_deductible_cents: null,
  coverage_b_limit_cents: null,
  coverage_b_deductible_cents: null,
  building_type: null,
  occupancy: null,
};

type Item = Settlement["sheet"]["items"][number];

function item(number: number, changes: Partial<Item> = {}): Item {
  return {
    id: `0197a3b0-0000-7000-8000-${String(number).padStart(12, "0")}`,
    description: `Item ${number}`,
    location: "living_area",
    replacement_cost_cents: 40_000,
    age_years: null,
    condition_note: null,
    ...changes,
  };
}

// The fake with `items` saved on its sheet already.
async function apiWith(items: readonly Item[], claim: FakeClaim = REVIEWED): Promise<ClaimsApi> {
  const api = createFakeClaimsApi({ claims: [claim] });
  if (items.length > 0) {
    await api.replaceSettlementSheet(ID, { revision: 0, items, facts: BLANK_FACTS });
  }
  return api;
}

function open(api: ClaimsApi) {
  return renderClaims(api, { url: "/?open=claim-1" });
}

async function savedItems(api: ClaimsApi): Promise<readonly string[]> {
  const { sheet } = await api.getSettlement(ID);
  return sheet.items.map(({ description }) => description);
}

function fill(label: string, value: string): void {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

// Typing is finished once the field is left.
function finish(label: string, value: string): void {
  fill(label, value);
  fireEvent.blur(screen.getByLabelText(label));
}

function press(name: string): void {
  fireEvent.click(screen.getByRole("button", { name }));
}

// Nothing to do on an empty sheet but add, so the form is open. A guessed location would
// change what the Policy covers, so it starts blank and is asked for.
test("an item is added only with a description, a location and a cost", async () => {
  const api = await apiWith([]);
  open(api);
  const where = await screen.findByLabelText("Where it was");
  expect(where).toHaveProperty("value", "");

  fill("What was damaged", "Drywall, 620 sq ft");
  press("Add item");

  expect(where.getAttribute("aria-invalid")).toBe("true");
  expect(screen.getByLabelText("New cost").getAttribute("aria-invalid")).toBe("true");
  expect(document.activeElement).toBe(where);
  expect(await savedItems(api)).toEqual([]);

  fill("Where it was", "basement");
  fill("New cost", "1,860.50");
  press("Add item");

  await waitFor(async () => {
    expect((await api.getSettlement(ID)).sheet.items).toEqual([
      {
        id: expect.any(String),
        description: "Drywall, 620 sq ft",
        location: "basement",
        replacement_cost_cents: 186_050,
        age_years: null,
        condition_note: null,
      },
    ]);
  });
  expect(screen.getByLabelText("New cost, item 1")).toHaveProperty("value", "$1,860.50");
});

// Several items are typed in a row, and a slip among them is undone without leaving the form.
test("an item can be added with another started, and taken back", async () => {
  const api = await apiWith([]);
  open(api);
  await screen.findByLabelText("Where it was");
  fill("What was damaged", "Desk");
  fill("Where it was", "outside");
  fill("New cost", "400");

  press("Add and start another");

  await waitFor(() => {
    expect(document.activeElement).toBe(screen.getByLabelText("What was damaged"));
  });
  expect(screen.getByLabelText("What was damaged")).toHaveProperty("value", "");
  expect(screen.getByLabelText("Where it was")).toHaveProperty("value", "");
  await waitFor(async () => {
    expect(await savedItems(api)).toEqual(["Desk"]);
  });

  press('Undo: "Desk" added.');

  await waitFor(async () => {
    expect(await savedItems(api)).toEqual([]);
  });
});

test("a new item that was closed by mistake comes back as it was typed", async () => {
  open(await apiWith([item(1)]));
  fireEvent.click(await screen.findByRole("button", { name: "Add an item" }));
  fill("What was damaged", "Desk");
  press("Cancel");
  expect(screen.queryByLabelText("What was damaged")).toBeNull();

  press("Undo: Your new item was discarded.");

  expect(screen.getByLabelText("What was damaged")).toHaveProperty("value", "Desk");
});

test("a change is saved by itself once the field is left", async () => {
  const api = await apiWith([item(1)]);
  open(api);
  await screen.findByLabelText("Age in years, item 1");

  fill("Age in years, item 1", "12");
  expect((await api.getSettlement(ID)).sheet.items).toEqual([item(1)]);
  fireEvent.blur(screen.getByLabelText("Age in years, item 1"));
  finish("Condition note, item 1", "Worn");
  fireEvent.change(screen.getByLabelText("Location, item 1"), { target: { value: "basement" } });

  await waitFor(async () => {
    expect((await api.getSettlement(ID)).sheet.items).toEqual([
      item(1, { age_years: 12, condition_note: "Worn", location: "basement" }),
    ]);
  });
  expect(await screen.findByText("All changes saved")).toBeDefined();
});

// It would be refused anyway, and the rest of the sheet must not wait for it.
test("an invalid value stays in its field and is not sent", async () => {
  const api = await apiWith([item(1)]);
  open(api);
  await screen.findByLabelText("New cost, item 1");

  finish("New cost, item 1", "0");
  finish("Age in years, item 1", "3");

  const cost = screen.getByLabelText("New cost, item 1");
  expect(cost).toHaveProperty("value", "0");
  expect(cost.getAttribute("aria-invalid")).toBe("true");
  const helpId = cost.getAttribute("aria-describedby") ?? "";
  expect(document.querySelector(`[id="${helpId}"]`)?.textContent).toBe(
    "Enter an amount from $0.01 to $10,000,000.",
  );
  await waitFor(async () => {
    expect((await api.getSettlement(ID)).sheet.items).toEqual([item(1, { age_years: 3 })]);
  });
  expect(cost).toHaveProperty("value", "0");
});

test("removing an item asks first, and the item can be put back in its place", async () => {
  const api = await apiWith([item(1), item(2), item(3)]);
  open(api);
  fireEvent.click(await screen.findByRole("button", { name: "Remove item 2" }));

  const question = screen.getByRole("alertdialog", { name: "Remove item 2?" });
  expect(question.textContent).toContain('This removes "Item 2".');
  // The safe answer is the one that Enter gives.
  expect(document.activeElement).toBe(within(question).getByRole("button", { name: "Keep" }));
  press("Keep");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Remove item 2" }));
  press("Remove item 2");
  press("Remove");

  await waitFor(async () => {
    expect(await savedItems(api)).toEqual(["Item 1", "Item 3"]);
  });
  press('Undo: Removed "Item 2".');
  await waitFor(async () => {
    expect(await savedItems(api)).toEqual(["Item 1", "Item 2", "Item 3"]);
  });
});

// A recommendation can't take more, and a refusal after typing one would be too late.
test("a sheet with 30 items takes no more", async () => {
  open(await apiWith(Array.from({ length: 30 }, (_, index) => item(index + 1))));

  expect(await screen.findByRole("button", { name: "Add an item" })).toHaveProperty(
    "disabled",
    true,
  );
  expect(screen.getByText("30 items is the most.")).toBeDefined();
  expect(screen.getByText("30 of at most 30 items · $12,000 to replace")).toBeDefined();
});

// The Review is a record of what was decided about the document. Its gaps are filled beside
// it, and what it says isn't offered for a change.
test("facts fill the gaps of the Review and leave it as it is", async () => {
  const api = await apiWith([]);
  open(api);
  const facts = within(await screen.findByRole("region", { name: "Settlement Facts" }));
  expect(facts.getByText("Single-family dwelling")).toBeDefined();
  expect(facts.getByText("$200,000")).toBeDefined();
  expect(facts.queryByLabelText(/^Building coverage limit/u)).toBeNull();

  finish("Full replacement cost of the house", "310000");
  finish("Building deductible (blank in the Review)", "0");
  fireEvent.change(facts.getByLabelText("Occupancy (blank in the Review)"), {
    target: { value: "tenant_occupied" },
  });
  fireEvent.change(facts.getByLabelText("Elevated, with below-floor limits"), {
    target: { value: "no" },
  });

  await waitFor(async () => {
    expect((await api.getSettlement(ID)).sheet.facts).toEqual({
      ...BLANK_FACTS,
      full_replacement_cost_cents: 31_000_000,
      coverage_a_deductible_cents: 0,
      occupancy: "tenant_occupied",
      below_floor_limits: "no",
    });
  });
  expect((await api.getClaim(ID)).reviewed).toEqual(REVIEWED.reviewed ?? []);
  // Still an input: what the Adjuster added, they can change.
  expect(screen.getByLabelText("Building deductible (blank in the Review)")).toHaveProperty(
    "value",
    "$0",
  );
});

// Two tabs on one Claim. Neither may undo what the other saved, or drop a half-typed value.
test("a change made elsewhere is taken over, and what was being typed is kept", async () => {
  const api = await apiWith([item(1)]);
  open(api);
  await screen.findByLabelText("Description, item 1");
  await api.replaceSettlementSheet(ID, {
    revision: 1,
    items: [item(1, { age_years: 9 }), item(2)],
    facts: BLANK_FACTS,
  });

  fill("Condition note, item 1", "Half a sen");
  finish("New cost, item 1", "500");

  expect(await screen.findByText(/^This sheet had changed since you opened it/u)).toBeDefined();
  expect((await api.getSettlement(ID)).sheet.items).toEqual([
    item(1, { age_years: 9, replacement_cost_cents: 50_000 }),
    item(2),
  ]);
  expect(screen.getByLabelText("Description, item 2")).toBeDefined();
  expect(screen.getByLabelText("Condition note, item 1")).toHaveProperty("value", "Half a sen");
});

// The database may be asleep for longer than the page keeps trying.
test("changes that couldn't be saved stay, and go together with the next try", async () => {
  const fake = await apiWith([item(1)]);
  const server = { isAway: true };
  const api: ClaimsApi = {
    ...fake,
    replaceSettlementSheet: async (id, sheet) =>
      server.isAway ? failWith({ kind: "Unavailable" })() : fake.replaceSettlementSheet(id, sheet),
  };
  open(api);
  await screen.findByLabelText("Age in years, item 1");

  finish("Age in years, item 1", "3");
  finish("Description, item 1", "Desk");

  expect((await screen.findByRole("alert")).textContent).toContain("isn't answering right now");
  expect(screen.getByLabelText("Age in years, item 1")).toHaveProperty("value", "3");
  server.isAway = false;
  press("Try again");

  await waitFor(async () => {
    expect((await api.getSettlement(ID)).sheet.items).toEqual([
      item(1, { age_years: 3, description: "Desk" }),
    ]);
  });
  await waitFor(() => {
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

// The page checks with the same schema, so this takes a server newer than the page. Its
// refusal still belongs at the field.
test("a value the server refuses is marked at its field", async () => {
  const errors = [{ path: "/items/1/replacement_cost_cents", code: "out_of_range" }];
  const api: ClaimsApi = {
    ...(await apiWith([item(1), item(2)])),
    replaceSettlementSheet: failWith({ kind: "InvalidInput", errors }),
  };
  open(api);
  await screen.findByLabelText("New cost, item 2");

  finish("New cost, item 2", "500");

  await waitFor(() => {
    expect(screen.getByLabelText("New cost, item 2").getAttribute("aria-invalid")).toBe("true");
  });
  expect(screen.getByLabelText("New cost, item 1").getAttribute("aria-invalid")).not.toBe("true");
});

// Proposed in another tab: what is on the sheet is decided and can only be read.
test("the sheet of a Claim that is Settlement Proposed can only be read", async () => {
  const fake = await apiWith([]);
  const api: ClaimsApi = {
    ...fake,
    getClaim: async (id) => ({ ...(await fake.getClaim(id)), state: "settlement_proposed" }),
    getSettlement: async (id) => {
      const { warnings } = await fake.getSettlement(id);
      return { warnings, sheet: { revision: 1, items: [item(1)], facts: BLANK_FACTS } };
    },
  };
  open(api);

  const sheet = within(await screen.findByRole("region", { name: "Damaged Items" }));
  expect(sheet.getByText("Item 1")).toBeDefined();
  expect(sheet.getByText("$400")).toBeDefined();
  expect(screen.getByText("Settlement Proposed")).toBeDefined();
  expect(screen.queryAllByRole("textbox")).toEqual([]);
  expect(screen.queryAllByRole("combobox")).toEqual([]);
  expect(screen.queryByRole("button", { name: /item/u })).toBeNull();
});

// Later slices send them. A page that didn't know one couldn't show the Claim at all.
test("every warning is said in words, and none blocks anything", async () => {
  const fake = await apiWith([], {
    ...REVIEWED,
    reviewed: [
      { field: "date_of_loss", decision: "accept", value: "2026-08-06" },
      { field: "date_signed", decision: "accept", value: "2026-10-19" },
    ],
    warnings: [
      { check: "signed_late", fields: ["date_of_loss", "date_signed"] },
      { check: "unsigned", fields: ["signature_present"] },
      { check: "undated", fields: ["date_signed"] },
    ],
  });
  const api: ClaimsApi = {
    ...fake,
    getSettlement: async (id) => ({
      ...(await fake.getSettlement(id)),
      warnings: [
        { check: "loss_avoidance_only" },
        { check: "condominium_as_one_unit" },
        { check: "underinsured" },
        { check: "building_not_insured" },
        { check: "payable_above_claimed" },
      ],
    }),
  };
  open(api);

  await screen.findByLabelText("What was damaged");
  const said = screen.getAllByRole("listitem").map(({ textContent }) => textContent);
  expect(said).toContain(
    "Signed 74 days after the loss. The Policy allows 60 unless FEMA extended the deadline.",
  );
  expect(said).toContain("No signature found. The Policy requires a signed, sworn statement.");
  expect(said).toContain("No signing date, so the 60-day deadline can't be checked.");
  expect(
    said.filter((text) => /^(?:Loss avoidance|Condominium|Underinsured)/u.test(text ?? "")),
  ).toHaveLength(3);
  expect(said).toContain(
    "Building not insured. The Dwelling Form doesn't insure this type of building, so building items aren't covered. Contents still can be.",
  );
  expect(said).toContain(
    "More than claimed. The amount payable is above what the Claimant claimed. FEMA expects a supplemental Proof of Loss.",
  );
});

test("a settlement that can't be loaded says so, and the Review stays readable", async () => {
  open({ ...(await apiWith([])), getSettlement: failWith({ kind: "UpstreamFailed" }) });

  expect((await screen.findByRole("alert")).textContent).toContain("went wrong on our side");
  expect(screen.getByRole("columnheader", { name: "As written" })).toBeDefined();
});
