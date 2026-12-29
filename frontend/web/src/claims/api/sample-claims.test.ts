import { expect, test } from "bun:test";

import { SAMPLE_CLAIMS } from "@/claims";
import { PERSONAS } from "@/shared/persona";

// After a rename in personas.json, demo mode would show nobody the renamed Persona's Claims.
test("every sample Claim belongs to an Adjuster that demo mode offers", () => {
  const strays = SAMPLE_CLAIMS.filter(
    ({ owner }) => !PERSONAS.some(({ id, role }) => id === owner && role === "adjuster"),
  );

  expect(strays).toEqual([]);
});

// The warning would name somebody who isn't there.
test("a sample Claim's likely duplicate names the Persona who opened it", () => {
  const openers = SAMPLE_CLAIMS.flatMap(({ likelyDuplicate }) => {
    const other = SAMPLE_CLAIMS.find((c) => c.claimNumber === likelyDuplicate?.claimNumber);
    const owner = PERSONAS.find(({ id }) => id === other?.owner);
    return likelyDuplicate ? [[likelyDuplicate.opener, owner?.displayName]] : [];
  });

  expect(openers).toEqual([["Adjuster (FL)", "Adjuster (FL)"]]);
});
