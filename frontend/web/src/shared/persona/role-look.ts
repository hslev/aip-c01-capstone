import type { StaffRole } from "@/shared/auth";

// Colour means role, in the Persona list and on the Dev Panel's button. It never stands
// alone: the name is always beside it.
export const ROLE_LOOK: Record<StaffRole, { label: string; dot: string; button: string }> = {
  adjuster: {
    label: "Adjuster",
    dot: "bg-sky-600",
    button: "bg-sky-700 text-white hover:bg-sky-800",
  },
  "claims-supervisor": {
    label: "Claims Supervisor",
    dot: "bg-violet-600",
    button: "bg-violet-700 text-white hover:bg-violet-800",
  },
  analyst: {
    label: "Analyst",
    dot: "bg-emerald-600",
    button: "bg-emerald-700 text-white hover:bg-emerald-800",
  },
  admin: {
    label: "Admin",
    dot: "bg-rose-600",
    button: "bg-rose-700 text-white hover:bg-rose-800",
  },
};
