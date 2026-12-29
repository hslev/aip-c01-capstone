// Before any schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

// Runtime config (#34 §11): public identifiers only. OpenTofu writes
// /config.json from its outputs at deploy time, so one build serves every
// environment. Dev, preview and Playwright serve dev/config.json instead.
// `environment` has no default: it decides whether developer-only UI ships.
const AppConfigSchema = z.object({
  environment: z.enum(["local", "dev", "prod"]),
  apiUrl: z.url({ protocol: /^https$/ }),
  // The WebSocket for live updates.
  liveUrl: z.url({ protocol: /^wss$/ }),
  // Where the Dev Panel's own service is; only the `dev` environment has one.
  devToolsUrl: z.url({ protocol: /^https$/ }).optional(),
  cognito: z.object({
    userPoolId: z.string().min(1),
    userPoolClientId: z.string().min(1),
    domain: z.string().min(1),
  }),
});

export type AppConfig = z.infer<typeof AppConfigSchema>;

// `fetchFn` is injectable so tests can serve any config without a server.
export async function loadConfig(
  fetchFn: (url: string) => Promise<Response> = fetch,
): Promise<AppConfig> {
  const response = await fetchFn("/config.json");
  if (!response.ok) {
    throw new Error(`GET /config.json failed with HTTP ${response.status}`);
  }
  const parsed = AppConfigSchema.safeParse(await response.json());
  if (!parsed.success) {
    throw new Error(`/config.json is invalid:\n${z.prettifyError(parsed.error)}`);
  }
  return parsed.data;
}
