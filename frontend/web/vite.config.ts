import { readFileSync } from "node:fs";

import babel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

import securityHeaders from "./security-headers.json" with { type: "json" };

type Handler = (
  req: unknown,
  res: { setHeader: (name: string, value: string) => void; end: (body: Buffer) => void },
) => void;

function serveFakeConfig(server: { middlewares: { use: (path: string, fn: Handler) => void } }) {
  server.middlewares.use("/config.json", (_req, res) => {
    res.setHeader("Content-Type", "application/json");
    res.end(readFileSync(new URL("dev/config.json", import.meta.url)));
  });
}

// Serves dev/config.json as /config.json in `vite dev` and `vite preview` only,
// so the build output never ships a fake config (OpenTofu uploads the real one).
function fakeRuntimeConfig(): Plugin {
  return {
    name: "fake-runtime-config",
    configureServer: serveFakeConfig,
    configurePreviewServer: serveFakeConfig,
  };
}

// Vite requires a default export from its config file (oxlint override in frontend/.oxlintrc.json).
export default defineConfig({
  // React Compiler through Babel: the stable path (plugin-react's Rust compiler is experimental).
  plugins: [
    react(),
    babel({ presets: [reactCompilerPreset()] }),
    tailwindcss(),
    fakeRuntimeConfig(),
  ],
  // Resolve `@/*` from tsconfig `paths`, so the alias is declared once.
  resolve: { tsconfigPaths: true },
  build: { outDir: "dist", emptyOutDir: true },
  // The production headers (security-headers.json, also the source for the
  // CloudFront response headers), so Playwright journeys run under the real CSP.
  // Not on the dev server: its HMR client needs inline scripts.
  preview: { headers: securityHeaders },
});
