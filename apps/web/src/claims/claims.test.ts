import { expect, test } from "bun:test";
import { claimLabel } from "./index";
test("label", () => expect(claimLabel("c1", 150)).toBe("c1: 1.50"));
