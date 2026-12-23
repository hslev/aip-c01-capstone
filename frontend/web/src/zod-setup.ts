import { z } from "zod";

// Zod 4 probes `new Function` for its JIT, which the strict CSP reports as an
// `eval` violation (#34 §4). The probe runs when a schema is *constructed*, so
// this module must run before any module that defines a schema. It is
// main.tsx's first import, and every module that builds a schema imports it
// too: once the build splits a lazy chunk (the Dev Panel shell), modules both
// chunks share move into a common chunk that runs before main.tsx's own code.
// The Playwright journeys catch a regression.
z.config({ jitless: true });
