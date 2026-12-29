import { expect, test } from "bun:test";
import { useQueryClient } from "@tanstack/react-query";
import { act, fireEvent, screen } from "@testing-library/react";
import { Bug, Gauge, Palette } from "lucide-react";
import { Component, type ReactNode } from "react";

import { type DevPanelButton, type DevTool, DevPanelGate } from "@/shared/dev-panel";

import { testConfig } from "../../../test/config";
import { renderWithQueryClient } from "../../../test/render";

const localConfig = testConfig({ environment: "local" });

function fakeTool(id: string, title: string, extra: Partial<DevTool> = {}): DevTool {
  return {
    id,
    title,
    icon: Bug,
    Body: function FakeBody() {
      return <p>{title} body</p>;
    },
    ...extra,
  };
}

const tools: DevTool[] = [
  fakeTool("first", "First tool", { icon: Gauge, defaultOpen: true }),
  fakeTool("second", "Second tool", { icon: Palette }),
  fakeTool("third", "Third tool"),
];

async function openPanel(devTools: DevTool[]): Promise<void> {
  renderWithQueryClient(<DevPanelGate config={localConfig} loadTools={async () => devTools} />);
  fireEvent.click(await screen.findByRole("button", { name: /^Open Dev Panel/ }));
}

function sectionTrigger(title: string): HTMLElement {
  return screen.getByRole("button", { name: title });
}

// Every Dev Tool gets its own section, in the order the tools list gives.
test("opening the Dev Panel shows one section per Dev Tool, in order", async () => {
  await openPanel(tools);

  const titles = screen
    .getAllByRole("button", { name: /tool$/ })
    .map((trigger) => trigger.textContent);
  expect(titles).toEqual(["First tool", "Second tool", "Third tool"]);
});

// A tool chooses whether its section starts expanded; the rest start collapsed.
test("only Dev Tools marked defaultOpen start expanded", async () => {
  await openPanel(tools);

  expect(sectionTrigger("First tool").getAttribute("aria-expanded")).toBe("true");
  expect(sectionTrigger("Second tool").getAttribute("aria-expanded")).toBe("false");
  expect(sectionTrigger("Third tool").getAttribute("aria-expanded")).toBe("false");
});

// Opening one section never closes another, so tools can be compared side by side.
test("several Dev Panel sections can be open at once", async () => {
  await openPanel(tools);

  fireEvent.click(sectionTrigger("Third tool"));

  expect(sectionTrigger("First tool").getAttribute("aria-expanded")).toBe("true");
  expect(sectionTrigger("Third tool").getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText("Third tool body")).toBeDefined();
});

// Catches what the lazy shell throws while loading, so the test can read it.
class CaughtError extends Component<{ children: ReactNode }, { message: string | null }> {
  override state = { message: null };

  static getDerivedStateFromError(error: unknown) {
    return { message: error instanceof Error ? error.message : String(error) };
  }

  override render() {
    return this.state.message === null ? (
      this.props.children
    ) : (
      <p role="alert">{this.state.message}</p>
    );
  }
}

// Two tools with one id would share a React key and a settings namespace, so
// the Dev Panel refuses to start instead of mixing them up.
test("a duplicate Dev Tool id fails Dev Panel startup", async () => {
  const silenced = console.error;
  console.error = () => {};
  try {
    renderWithQueryClient(
      <CaughtError>
        <DevPanelGate
          config={localConfig}
          loadTools={async () => [fakeTool("same", "One tool"), fakeTool("same", "Other tool")]}
        />
      </CaughtError>,
    );

    expect((await screen.findByRole("alert")).textContent).toContain('"same"');
  } finally {
    console.error = silenced;
  }
});

function FakeOverlay() {
  return <p>overlay on</p>;
}

// An Overlay outlives the closed sheet, e.g. an outline drawn over the app.
test("a Dev Tool's Overlay is mounted while the sheet is closed", async () => {
  renderWithQueryClient(
    <DevPanelGate
      config={localConfig}
      loadTools={async () => [
        fakeTool("outlined", "Outlined tool", {
          Overlay: FakeOverlay,
        }),
      ]}
    />,
  );

  expect(await screen.findByText("overlay on")).toBeDefined();
  expect(screen.queryByRole("dialog")).toBeNull();
});

async function findPanelButton(devTools: DevTool[]): Promise<HTMLElement> {
  renderWithQueryClient(<DevPanelGate config={localConfig} loadTools={async () => devTools} />);
  return screen.findByRole("button", { name: /^Open Dev Panel/ });
}

// Developers read the build off the closed panel unless a tool has something better to say.
test("without a Dev Tool that labels it, the Dev Panel button shows the version", async () => {
  const button = await findPanelButton(tools);

  expect(button.textContent).toBe("Open Dev Panellocalv9.9.9");
});

// The label may change without a reload, and go away: then the button is as it was.
test("a Dev Tool labels and colours the Dev Panel button for as long as it wants to", async () => {
  let shown: DevPanelButton | null = { label: "Recording", className: "bg-red-700" };
  const listeners = new Set<() => void>();
  const show = (next: DevPanelButton | null): void => {
    act(() => {
      shown = next;
      for (const listener of listeners) {
        listener();
      }
    });
  };
  const button = await findPanelButton([
    fakeTool("silent", "Silent tool"),
    fakeTool("recorder", "Recorder tool", {
      button: {
        // A new object each time, as a tool may well return.
        current: () => (shown === null ? null : { ...shown }),
        onChange: (listener) => {
          listeners.add(listener);
          return () => {
            listeners.delete(listener);
          };
        },
      },
    }),
  ]);
  expect(button.textContent).toBe("Open Dev PanellocalRecording");
  expect(button.classList.contains("bg-red-700")).toBe(true);

  show({ label: "Paused" });
  expect(button.textContent).toBe("Open Dev PanellocalPaused");
  expect(button.classList.contains("bg-red-700")).toBe(false);

  show(null);
  expect(button.textContent).toBe("Open Dev Panellocalv9.9.9");
});

// The Dev Panel keeps its own Dev Settings under a reserved id; a tool taking
// it would overwrite them, so the Dev Panel refuses to start.
test("a Dev Tool with the Dev Panel's reserved id fails Dev Panel startup", async () => {
  const silenced = console.error;
  console.error = () => {};
  try {
    renderWithQueryClient(
      <CaughtError>
        <DevPanelGate
          config={localConfig}
          loadTools={async () => [fakeTool("dev-panel", "Sly tool")]}
        />
      </CaughtError>,
    );

    expect((await screen.findByRole("alert")).textContent).toContain("reserved");
  } finally {
    console.error = silenced;
  }
});

// A tool that reads the app's query cache, as one inspecting queries would.
function QueryClientBody() {
  const queryClient = useQueryClient();
  return <p>{queryClient.getQueryCache().getAll().length} queries cached</p>;
}

// The gate renders inside main.tsx's providers, so a tool body can use the
// app's query client instead of building its own.
test("a Dev Tool body renders inside the app's query client", async () => {
  await openPanel([
    fakeTool("queries", "Queries tool", { Body: QueryClientBody, defaultOpen: true }),
  ]);

  expect(screen.getByText("0 queries cached")).toBeDefined();
});
