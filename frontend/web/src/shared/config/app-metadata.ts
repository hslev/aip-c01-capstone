// Before any schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

// Build metadata (#75), stamped in by Vite `define` from the root VERSION
// file, the commit and the build clock. Environment and API URL are not here:
// they are deploy-time facts in the runtime /config.json (config.ts).
const AppMetadataSchema = z.object({
  version: z.string().regex(/^\d+\.\d+\.\d+$/, "plain MAJOR.MINOR.PATCH, no `v`"),
  // "unknown" when the build ran outside a git checkout.
  commitSha: z.union([z.string().regex(/^[0-9a-f]{40}$/), z.literal("unknown")]),
  buildTime: z.iso.datetime(),
});

export type AppMetadata = z.infer<typeof AppMetadataSchema>;

export function parseAppMetadata(raw: unknown): AppMetadata {
  const parsed = AppMetadataSchema.safeParse(raw);
  if (!parsed.success) {
    throw new Error(`build metadata is invalid:\n${z.prettifyError(parsed.error)}`);
  }
  return parsed.data;
}

export const appMetadata: AppMetadata = parseAppMetadata(APP_BUILD_METADATA);
