// Preloaded by bunfig.toml before every test file.
import { GlobalRegistrator } from "@happy-dom/global-registrator";
import { afterEach } from "bun:test";

// The DOM must exist before Testing Library or React DOM load, so they are
// imported dynamically after registration rather than at the top of the file.
GlobalRegistrator.register();

const { cleanup } = await import("@testing-library/react");

// Unmount whatever a test rendered and forget Dev Settings and the Persona, so tests
// never see each other's DOM or state.
afterEach(() => {
  cleanup();
  localStorage.clear();
  sessionStorage.clear();
});
