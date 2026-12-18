import babel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Vite requires a default export from its config file (oxlint override in frontend/.oxlintrc.json).
export default defineConfig({
  // React Compiler through Babel: the stable path (plugin-react's Rust compiler is experimental).
  plugins: [react(), babel({ presets: [reactCompilerPreset()] }), tailwindcss()],
  // Resolve `@/*` from tsconfig `paths`, so the alias is declared once.
  resolve: { tsconfigPaths: true },
  build: { outDir: "dist", emptyOutDir: true },
});
