import { defineConfig } from "orval";

// Orval turns the HTTP API's OpenAPI document into Zod schemas for the web
// app's api/ layer, which parses every response with them (never casts).
// `mise run //frontend/api-client:gen` runs it only once the spec exists.
export default defineConfig({
  api: {
    input: { target: "../../backend/shared/contracts/openapi/api.json" },
    output: {
      client: "zod",
      mode: "single",
      target: "src/generated/api.ts",
    },
  },
});
