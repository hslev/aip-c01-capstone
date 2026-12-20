// Frontend module rules (#28 §8, #34, #49). Every rule is `error`: there is no
// baseline. Paths are relative to frontend/web (the task's working directory).
// Rule names are the ids that frontend/CODING_STANDARDS.md and the planted fixtures cite.

/** Top-level folders under src/ that are not feature folders. */
const NOT_FEATURES = "shared|styles";
/** Deepest folder module the no-deep-import rule covers (src/a/b/c/d). */
const MAX_MODULE_DEPTH = 4;

/**
 * no-deep-import, for folder modules `depth` levels below src/: a module's
 * interface is its root files; its subfolders are private to it. Two rules per
 * depth, because depcruise can only feed capture groups from `from` into `to`:
 * importers at least `depth` deep may only reach into their own module, and
 * shallower importers may not reach that deep at all.
 * src/ and src/shared/ are containers, not modules: shared/ui/button.tsx is a
 * root file of the shared/ui module. The regexes avoid nested quantifiers,
 * which depcruise rejects as unsafe.
 */
function noDeepImportRules(depth) {
  const containersExcluded = depth === 1 ? `(?!(?:${NOT_FEATURES})/)` : "";
  const into = `^src/${containersExcluded}${"[^/]+/".repeat(depth + 1)}`;
  const ownModule = `^src/${Array.from({ length: depth }, (_, i) => `$${i + 1}/`).join("")}`;
  const rule = {
    name: "no-deep-import",
    comment:
      "Import a folder module through its root files (index.ts or other root files); its subfolders are private.",
    severity: "error",
  };
  return [
    {
      ...rule,
      from: { path: `^src/${"([^/]+)/".repeat(depth)}` },
      to: { path: into, pathNot: ownModule },
    },
    {
      ...rule,
      from: { path: "^src/", pathNot: `^src/${"[^/]+/".repeat(depth)}` },
      to: { path: into },
    },
  ];
}

/** @type {import("dependency-cruiser").IConfiguration} */
module.exports = {
  forbidden: [
    ...Array.from({ length: MAX_MODULE_DEPTH }, (_, i) => noDeepImportRules(i + 1)).flat(),
    {
      name: "shared-not-to-features",
      comment: "shared/ is used by feature folders and never imports one.",
      severity: "error",
      from: { path: "^src/shared/" },
      to: { path: `^src/(?!(?:${NOT_FEATURES})/)[^/]+/` },
    },
    {
      name: "no-runtime-cycle",
      comment:
        "No import cycles at runtime. Type-only imports (`import type`) are erased, so cycles through them are allowed.",
      severity: "error",
      from: {},
      to: {
        circular: true,
        dependencyTypesNot: ["type-only"],
        viaOnly: { dependencyTypesNot: ["type-only"] },
      },
    },
    {
      name: "features-independent",
      comment:
        "Feature folders (claims/, portfolio/, ...) never import each other; share through shared/ or the router.",
      severity: "error",
      from: { path: `^src/(?!(?:${NOT_FEATURES})/)([^/]+)/` },
      to: { path: `^src/(?!(?:${NOT_FEATURES})/)[^/]+/`, pathNot: "^src/$1/" },
    },
    {
      name: "only-api-imports-api-client",
      comment:
        "Only a feature's api/ layer imports @capstone/api-client (generated clients, contract types); the rest of the UI gets server data through state/hooks.",
      severity: "error",
      from: { path: "^src/", pathNot: "^src/.*/api/" },
      to: { path: "(^|/)api-client/" },
    },
    {
      name: "layers-ui-state-api",
      comment:
        "Inside a feature: ui/ → state/ or hooks/ → api/. A lower layer never imports a higher one, and ui/ never skips to api/.",
      severity: "error",
      from: { path: "^src/.*/(state|hooks|api)/" },
      to: { path: "^src/.*/ui/" },
    },
    {
      name: "layers-ui-state-api",
      severity: "error",
      from: { path: "^src/.*/api/" },
      to: { path: "^src/.*/(state|hooks)/" },
    },
    {
      name: "layers-ui-state-api",
      severity: "error",
      from: { path: "^src/.*/ui/" },
      to: { path: "^src/.*/api/" },
    },
    {
      name: "not-to-unresolvable",
      comment:
        "An import that doesn't resolve is invisible to every other rule (e.g. a workspace symlink that wasn't followed).",
      severity: "error",
      from: {},
      to: { couldNotResolve: true },
    },
  ],
  options: {
    doNotFollow: { path: "node_modules" },
    // See type-only imports too, so layering rules cover `import type`; the
    // cycle rule below ignores them, since they vanish at runtime.
    tsPreCompilationDeps: true,
    // Resolve the `@/*` alias from tsconfig paths.
    tsConfig: { fileName: "tsconfig.json" },
    // Bun's isolated linker installs workspace packages (api-client) as
    // symlinks. Following them to their real path (preserveSymlinks: false)
    // makes `@capstone/api-client` show up as ../api-client/... so the rules
    // can match it.
    preserveSymlinks: false,
    // enhanced-resolve's defaults are for plain JS: without the `exports`
    // field, these conditions and the .ts/.tsx extensions, workspace packages
    // that export TypeScript source don't resolve.
    enhancedResolveOptions: {
      exportsFields: ["exports"],
      conditionNames: ["import", "types", "default"],
      extensions: [".ts", ".tsx", ".js"],
      mainFields: ["module", "main", "types"],
    },
  },
};
