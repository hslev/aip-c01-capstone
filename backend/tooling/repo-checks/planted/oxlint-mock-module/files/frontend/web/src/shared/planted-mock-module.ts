import { mock } from "bun:test";

export function replaceApiModule(): void {
  void mock.module("@/shared/api", () => ({ createFakeApi: () => ({}) }));
}
