import { expect, test } from "bun:test";

import { parseFact, parseItemField, parseNewItem } from "./settlement-input";

// Money travels as whole cents, so what people type must not go through a fraction:
// 1,234.56 * 100 isn't a whole number in floating point.
test.each([
  ["1,234.56", 123_456],
  ["$ 1234.5", 123_450],
  ["8.29", 829],
  [" 10,000,000 ", 1_000_000_000],
  ["0.01", 1],
])("an amount typed as %p is read in cents", (typed, cents) => {
  expect(parseItemField("replacement_cost_cents", typed)).toEqual({ ok: true, value: cents });
});

// 12,34 could be a decimal comma, so it isn't guessed at.
test.each(["", "0", "0.00", "-5", "10,000,000.01", "12,34", "1.234", "abc", "1e3"])(
  "a replacement cost typed as %p is refused",
  (typed) => {
    expect(parseItemField("replacement_cost_cents", typed)).toEqual({ ok: false });
  },
);

function readAge(typed: string) {
  return parseItemField("age_years", typed);
}

test("an age is whole years from 0 to 150, or unknown", () => {
  expect(readAge("0")).toEqual({ ok: true, value: 0 });
  expect(readAge(" 150 ")).toEqual({ ok: true, value: 150 });
  expect(readAge("")).toEqual({ ok: true, value: null });
  for (const typed of ["151", "7.5", "-1", "seven"]) {
    expect(readAge(typed)).toEqual({ ok: false });
  }
});

test("a description needs text, a condition note doesn't", () => {
  expect(parseItemField("description", " Desk ")).toEqual({ ok: true, value: "Desk" });
  expect(parseItemField("description", "  ")).toEqual({ ok: false });
  expect(parseItemField("description", "x".repeat(301))).toEqual({ ok: false });
  expect(parseItemField("condition_note", "  ")).toEqual({ ok: true, value: null });
  expect(parseItemField("condition_note", "x".repeat(300)).ok).toBe(true);
});

// A stated $0 deductible is a fact; a house that costs nothing isn't.
test("a limit or deductible may be $0, the full replacement cost may not", () => {
  expect(parseFact("coverage_b_deductible_cents", "0")).toEqual({ ok: true, value: 0 });
  expect(parseFact("coverage_b_deductible_cents", "")).toEqual({ ok: true, value: null });
  expect(parseFact("full_replacement_cost_cents", "0")).toEqual({ ok: false });
});

test("a new item names every field in the way", () => {
  const id = "0197a3b0-0000-7000-8000-00000000000a";
  const blank = {
    description: "",
    location: "",
    replacement_cost_cents: "",
    age_years: "",
    condition_note: "",
  };

  expect(parseNewItem(id, blank)).toEqual({
    ok: false,
    invalid: ["description", "location", "replacement_cost_cents"],
  });
  expect(
    parseNewItem(id, {
      ...blank,
      description: "Desk",
      location: "living_area",
      replacement_cost_cents: "400",
    }),
  ).toEqual({
    ok: true,
    item: {
      id,
      description: "Desk",
      location: "living_area",
      replacement_cost_cents: 40_000,
      age_years: null,
      condition_note: null,
    },
  });
});
