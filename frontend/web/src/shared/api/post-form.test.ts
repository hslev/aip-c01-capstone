import { afterAll, beforeAll, expect, test } from "bun:test";
import { once } from "node:events";
import { createServer } from "node:http";
import { text } from "node:stream/consumers";

import { postForm } from "@/shared/api";

const bodies: string[] = [];

// Another origin than the page's, as the bucket is.
const storage = createServer((request, response) => {
  void text(request).then((body) => {
    if (request.method === "POST") {
      bodies.push(body);
    }
    response.writeHead(204, { "access-control-allow-origin": "*" }).end();
  });
});

beforeAll(async () => {
  storage.listen(0, "127.0.0.1");
  await once(storage, "listening");
});

afterAll(() => {
  storage.close();
});

function storageUrl(): string {
  const address = storage.address();
  return typeof address === "object" ? `http://127.0.0.1:${address?.port}/` : "";
}

const FILE = new File(["%PDF-"], "claim.pdf", { type: "application/pdf" });

// S3 ignores every form field that follows the file, so the order is part of the
// contract.
test("a form goes out with its fields first and the file last", async () => {
  const fields = { key: "claims/1/2", policy: "p" };

  const status = await postForm({
    url: storageUrl(),
    fields,
    file: FILE,
    onProgress: () => {},
  });

  expect(status).toBe(204);
  const names = [...(bodies[0] ?? "").matchAll(/ name="(?<name>[^"]+)"/gu)].map((m) => m[1]);
  expect(names).toEqual(["key", "policy", "file"]);
  expect(bodies[0]).toContain("%PDF-");
});

// The one failure with no status: worth waiting for and trying again.
test("storage that can't be reached is Unavailable", async () => {
  const sending = postForm({
    url: "http://127.0.0.1:1/",
    fields: {},
    file: FILE,
    onProgress: () => {},
  });

  expect(await sending.catch((error: unknown) => error)).toHaveProperty(
    "failure.kind",
    "Unavailable",
  );
});
