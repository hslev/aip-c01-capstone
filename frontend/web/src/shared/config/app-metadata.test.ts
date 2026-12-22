import { expect, test } from "bun:test";

import { appMetadata, parseAppMetadata } from "./app-metadata";

// Build metadata is stamped in by Vite `define` (vite.config.ts) and shown to
// people reporting a bug, so it must be the real release or fail loudly.
const stamped = {
  version: "0.1.0",
  commitSha: "e5ba6fc0d3a1b2c4d5e6f708192a3b4c5d6e7f80",
  buildTime: "2026-12-22T16:45:57.000Z",
};

test("well-formed build metadata parses into version, commit and build time", () => {
  expect(parseAppMetadata(stamped)).toEqual(stamped);
});

test("a build outside a git checkout reports its commit as unknown", () => {
  const outsideGit = { ...stamped, commitSha: "unknown" };

  expect(parseAppMetadata(outsideGit).commitSha).toBe("unknown");
});

test("a version that isn't plain semver is rejected", () => {
  expect(() => parseAppMetadata({ ...stamped, version: "v0.1.0" })).toThrow("version");
});

test("a build time that isn't an ISO timestamp is rejected", () => {
  expect(() => parseAppMetadata({ ...stamped, buildTime: "yesterday" })).toThrow("buildTime");
});

test("the module exposes the metadata stamped in at build time", () => {
  // bunfig.toml `define` stands in for Vite's, with a fixed test stamp.
  expect(appMetadata).toEqual({
    version: "0.0.0-test",
    commitSha: "unknown",
    buildTime: "2000-01-01T00:00:00.000Z",
  });
});
