import { z } from "zod";

// Zod 4 probes `new Function` for its JIT, which the strict CSP reports as an
// `eval` violation (#34 §4). The probe runs when a schema is *constructed*, so
// this module is main.tsx's first import: it must run before any module that
// defines a schema. The Playwright journeys catch a regression.
z.config({ jitless: true });
