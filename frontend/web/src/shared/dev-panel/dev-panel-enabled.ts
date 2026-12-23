import type { AppConfig } from "@/shared/config";

// The one visibility rule: the runtime config's environment, never Vite's
// `import.meta.env.DEV` or `MODE`, so the same build behaves per environment.
export function devPanelEnabled(config: Pick<AppConfig, "environment">): boolean {
  switch (config.environment) {
    case "local":
    case "dev":
      return true;
    case "prod":
      return false;
    default:
      return config.environment satisfies never;
  }
}
