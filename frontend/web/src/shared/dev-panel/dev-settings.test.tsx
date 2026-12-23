import { expect, test } from "bun:test";
import { fireEvent, render, screen } from "@testing-library/react";
import { Bug } from "lucide-react";
import { z } from "zod";

import type { AppConfig } from "@/shared/config";
import { type DevTool, DevPanelGate, useDevSetting } from "@/shared/dev-panel";

const localConfig: AppConfig = {
  environment: "local",
  apiUrl: "https://api.example.com",
  cognito: {
    userPoolId: "eu-central-1_example",
    userPoolClientId: "example-client-id",
    domain: "auth.example.com",
  },
};

function fakeTool(id: string, title: string, Body: DevTool["Body"]): DevTool {
  return { id, title, icon: Bug, Body };
}

function PlainBody() {
  return <p>plain body</p>;
}

// A tool that counts clicks in a Dev Setting, so a reload must keep the count.
function CounterBody() {
  const [count, setCount] = useDevSetting({
    toolId: "counter",
    key: "count",
    schema: z.number().int(),
    defaultValue: 0,
  });
  return (
    <button type="button" onClick={() => setCount(count + 1)}>
      Clicks: {count}
    </button>
  );
}

// Starts expanded, so its body shows as soon as the sheet opens.
const counterTool: DevTool = {
  ...fakeTool("counter", "Counter tool", CounterBody),
  defaultOpen: true,
};

function renderGate(tools: DevTool[]) {
  return render(<DevPanelGate config={localConfig} loadTools={async () => tools} />);
}

async function openPanel(): Promise<void> {
  fireEvent.click(await screen.findByRole("button", { name: /^Open Dev Panel/ }));
}

// Developers expand the sections they work with; a reload must not collapse them,
// but the sheet itself never reopens on its own.
test("expanded Dev Panel sections stay expanded after a reload, and the sheet starts closed", async () => {
  const tools = [
    fakeTool("kept", "Kept tool", PlainBody),
    fakeTool("other", "Other tool", PlainBody),
  ];
  const first = renderGate(tools);
  await openPanel();
  fireEvent.click(screen.getByRole("button", { name: "Kept tool" }));
  first.unmount();

  renderGate(tools);
  await screen.findByRole("button", { name: /^Open Dev Panel/ });
  expect(screen.queryByRole("dialog")).toBeNull();
  await openPanel();

  expect(screen.getByRole("button", { name: "Kept tool" }).getAttribute("aria-expanded")).toBe(
    "true",
  );
  expect(screen.getByRole("button", { name: "Other tool" }).getAttribute("aria-expanded")).toBe(
    "false",
  );
});

async function openCounter(): Promise<HTMLElement> {
  await openPanel();
  return screen.getByRole("button", { name: /^Clicks/ });
}

// A Dev Tool's state set through Dev Settings survives a reload.
test("a Dev Setting set in one render is read back after a reload", async () => {
  const first = renderGate([counterTool]);
  fireEvent.click(await openCounter());
  fireEvent.click(screen.getByRole("button", { name: /^Clicks/ }));
  expect(screen.getByRole("button", { name: /^Clicks/ }).textContent).toBe("Clicks: 2");
  first.unmount();

  renderGate([counterTool]);

  expect((await openCounter()).textContent).toBe("Clicks: 2");
});

// Stored values outlive code changes, so one that no longer fits its schema
// must not crash the tool.
test("a stored Dev Setting that fails its schema falls back to the default", async () => {
  localStorage.setItem("dev-panel:counter:count", JSON.stringify("not a number"));
  renderGate([counterTool]);

  expect((await openCounter()).textContent).toBe("Clicks: 0");
});

// The shell provides the Dev Settings context; prod never mounts it, so the
// hook must never read what a developer stored there.
test("useDevSetting outside the Dev Panel shell returns the default and ignores storage", () => {
  localStorage.setItem("dev-panel:counter:count", JSON.stringify(5));
  render(<CounterBody />);

  expect(screen.getByRole("button", { name: /^Clicks/ }).textContent).toBe("Clicks: 0");
});
