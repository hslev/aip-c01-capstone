// Before the schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import { z } from "zod";

import { STAFF_ROLES } from "@/shared/auth";

import personasJson from "./personas.json" with { type: "json" };

const PersonaSchema = z
  .strictObject({
    // Part of a user name and of a parameter's path in deployed `dev`.
    id: z
      .string()
      .regex(/^[a-z]+(?:-[a-z]+)*$/u)
      .brand<"CallerId">(),
    displayName: z.string().min(1),
    role: z.enum(STAFF_ROLES),
    region: z.string().regex(/^[A-Z]{2}$/u),
  })
  .readonly();

// A ready-made staff identity that a developer uses the app as. It holds no secret.
export type Persona = z.infer<typeof PersonaSchema>;

// personas.json is the only list: add or change a Persona there.
export const PERSONAS: readonly Persona[] = z.array(PersonaSchema).parse(personasJson);
