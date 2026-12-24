import { expect, test } from "bun:test";

import { cropAround } from "@/shared/pdf";

const POLICY_NUMBER = { page: 1, left: 0.68, top: 0.18, width: 0.09, height: 0.01 };

// A value alone says little: its label and its neighbours have to be in the picture.
test("a crop shows a small box with what stands around it", () => {
  const crop = cropAround([POLICY_NUMBER]);

  expect(crop.page).toBe(1);
  expect(crop.width).toBeCloseTo(0.5);
  expect(crop.height).toBeCloseTo(0.1);
  // Centred where there is room, moved back onto the page where there isn't.
  expect(crop.top).toBeCloseTo(0.135);
  expect(crop.left).toBeCloseTo(0.475);
  expect(cropAround([{ ...POLICY_NUMBER, left: 0.9 }]).left).toBeCloseTo(0.5);
  expect(cropAround([{ ...POLICY_NUMBER, top: 0 }]).top).toBe(0);
});

// A street and its second line are two boxes; what is on another page can't be shown
// in the same picture.
test("a crop takes in every box on the first one's page", () => {
  const crop = cropAround([
    { page: 2, left: 0.1, top: 0.2, width: 0.7, height: 0.01 },
    { page: 2, left: 0.1, top: 0.5, width: 0.2, height: 0.01 },
    { page: 3, left: 0, top: 0.9, width: 1, height: 0.1 },
  ]);

  expect(crop.page).toBe(2);
  expect(crop.top).toBeLessThan(0.2);
  expect(crop.top + crop.height).toBeGreaterThan(0.51);
  expect(crop.top + crop.height).toBeLessThan(0.6);
  expect(crop.left + crop.width).toBeGreaterThan(0.8);
});
