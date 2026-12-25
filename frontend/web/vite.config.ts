import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

import babel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";
import { z } from "zod";

import devConfig from "./dev/config.json" with { type: "json" };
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

// The files pdf.js asks for by name while it draws: fonts a document may leave out,
// and image decoders in plain JavaScript, since the CSP allows no WebAssembly. They
// keep their names, so the folder carries the version (src/shared/pdf).
function pdfjsFiles(): Plugin {
  // Not `import.meta.resolve`: Vite replaces it in a config file, and `vite preview`
  // on bun can't load the replacement.
  const { resolve } = createRequire(import.meta.url);
  const root = new URL(".", pathToFileURL(resolve("pdfjs-dist/package.json")));
  const manifest = z
    .object({ version: z.string() })
    .parse(JSON.parse(readFileSync(new URL("package.json", root), "utf8")));
  const folder = `assets/pdfjs-${manifest.version}`;
  const files = new Map(
    ["standard_fonts", "wasm"].flatMap((from) =>
      readdirSync(new URL(from, root))
        .filter((name) => !name.endsWith(".wasm") && !/quickjs/iu.test(name))
        .map((name) => [name, new URL(`${from}/${name}`, root)] as const),
    ),
  );
  return {
    name: "pdfjs-files",
    configureServer: (server) => {
      server.middlewares.use(`/${folder}`, (request, response, next) => {
        const name = request.url?.slice(1) ?? "";
        const file = files.get(name);
        if (file === undefined) {
          next();
          return;
        }
        if (name.endsWith(".js")) {
          response.setHeader("Content-Type", "text/javascript");
        }
        response.end(readFileSync(file));
      });
    },
    generateBundle() {
      for (const [name, file] of files) {
        this.emitFile({
          type: "asset",
          fileName: `${folder}/${name}`,
          source: readFileSync(file),
        });
      }
    },
  };
}

// The HEAD commit; CI checkouts also set GITHUB_SHA. A build outside a git
// checkout (the planted-fixture scratch copies) reports "unknown".
function commitSha(): string {
  if (process.env["GITHUB_SHA"]) return process.env["GITHUB_SHA"];
  try {
    return execFileSync("git", ["rev-parse", "HEAD"], { encoding: "utf8" }).trim();
  } catch {
    return "unknown";
  }
}

// Build metadata for src/shared/config/app-metadata.ts (#75); the root VERSION
// file is the one repo version.
const appMetadata = {
  version: readFileSync(new URL("../../VERSION", import.meta.url), "utf8").trim(),
  commitSha: commitSha(),
  buildTime: new Date().toISOString(),
};

// The commit in the HTML itself, so that a deployed site can be asked what it
// serves without running the app.
function commitTag(): Plugin {
  return {
    name: "commit-tag",
    transformIndexHtml: () => [
      { tag: "meta", attrs: { name: "commit", content: appMetadata.commitSha }, injectTo: "head" },
    ],
  };
}

// security-headers.json is also the source for CloudFront's headers, so what
// differs per environment is a placeholder: AUTH_ORIGINS, the two Cognito
// origins sign-in calls, and UPLOAD_ORIGIN, the bucket documents are sent to.
// infra/stacks/web fills them for the deployed site.
function previewHeaders(): Record<string, string> {
  const { domain, userPoolId } = devConfig.cognito;
  const region = userPoolId.split("_")[0];
  const authOrigins = `https://${domain} https://cognito-idp.${region}.amazonaws.com`;
  return Object.fromEntries(
    Object.entries(securityHeaders).map(([name, value]) => [
      name,
      value
        .replace("AUTH_ORIGINS", authOrigins)
        // The journeys' stand-in for the bucket (e2e/fake-claims-server.ts).
        .replace("UPLOAD_ORIGIN", "https://intake.invalid"),
    ]),
  );
}

// Vite requires a default export from its config file (oxlint override in frontend/.oxlintrc.json).
export default defineConfig({
  // React Compiler through Babel: the stable path (plugin-react's Rust compiler is experimental).
  plugins: [
    react(),
    babel({ presets: [reactCompilerPreset()] }),
    tailwindcss(),
    fakeRuntimeConfig(),
    commitTag(),
    pdfjsFiles(),
  ],
  // Replaces the identifier in app code with this literal at build time.
  define: { APP_BUILD_METADATA: JSON.stringify(appMetadata) },
  // Resolve `@/*` from tsconfig `paths`, so the alias is declared once.
  resolve: { tsconfigPaths: true },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Never inline small assets as data: URIs (Vite's default is under 4 KB):
    // the production CSP's `font-src 'self'` and `img-src 'self'` block them.
    assetsInlineLimit: 0,
  },
  // The production headers, so Playwright journeys run under the real CSP.
  // Not on the dev server: its HMR client needs inline scripts.
  preview: { headers: previewHeaders() },
});
