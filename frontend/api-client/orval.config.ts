import { readFileSync } from "node:fs";

import { defineConfig } from "orval";

const contracts = "../../backend/shared/contracts";

// Orval only reads OpenAPI, so the socket's message, a plain JSON Schema, becomes the
// one answer of a document made up here.
function documentOf(schemaFile: string) {
  const text = readFileSync(new URL(`${contracts}/${schemaFile}`, import.meta.url), "utf8");
  const {
    $schema: _,
    $defs,
    ...message
  } = JSON.parse(text.replaceAll("#/$defs/", "#/components/schemas/"));
  return {
    openapi: "3.1.0",
    info: { title: "What the site's WebSocket sends", version: "1" },
    paths: {
      "/ws": {
        get: {
          operationId: "receive",
          responses: {
            "200": {
              description: "A message",
              content: {
                "application/json": { schema: { $ref: `#/components/schemas/${message.title}` } },
              },
            },
          },
        },
      },
    },
    components: { schemas: { ...$defs, [message.title]: message } },
  };
}

// One exported schema per model, error bodies included.
const override = { zod: { generateReusableSchemas: true } };

// Orval turns the HTTP API's OpenAPI document and the socket's message into Zod
// schemas for the web app's api/ layer, which parses everything it receives with them
// (never casts). `mise run //frontend/api-client:gen` runs it.
export default defineConfig({
  api: {
    input: { target: `${contracts}/openapi/api.json` },
    output: { client: "zod", mode: "single", target: "src/generated/api.ts", override },
  },
  live: {
    input: { target: documentOf("schemas/claim_changed.v1.json") },
    output: { client: "zod", mode: "single", target: "src/generated/live.ts", override },
  },
});
