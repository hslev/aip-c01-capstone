module.exports = {
  forbidden: [
    { name: "no-circular", severity: "error", from: {}, to: { circular: true } },
    { name: "shared-not-to-features", severity: "error",
      from: { path: "src/shared" }, to: { path: "src/(claims|portfolio)" } },
    { name: "only-api-imports-workspace-libs", severity: "error",
      from: { pathNot: "src/api" }, to: { path: "api-client/" } },
  ],
  options: {
    tsPreCompilationDeps: true, combinedDependencies: true,
    tsConfig: { fileName: "tsconfig.json" },
    preserveSymlinks: false,
    enhancedResolveOptions: { exportsFields: ["exports"], conditionNames: ["import", "types", "default"], extensions: [".ts", ".tsx", ".js"], mainFields: ["module", "main", "types"] },
  },
};
