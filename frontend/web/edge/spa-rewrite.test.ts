import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

// Runs the file as CloudFront does: a plain script that defines `handler`.
function rewrite(uri: string): unknown {
  const source = readFileSync(new URL("spa-rewrite.js", import.meta.url), "utf8");
  return runInNewContext(`${source}; handler({ request: { uri } }).uri`, { uri });
}

// A reload or a bookmark asks the bucket for a route it has no object for; the
// app shell must answer, so the router can take over.
test.each(["/", "/portfolio", "/portfolio/", "/claims/3f2a/document"])(
  "the app route %s is served by the app shell",
  (uri) => {
    expect(rewrite(uri)).toBe("/index.html");
  },
);

// A missing asset must stay an error: index.html in place of a script is a
// blank page with a misleading MIME-type error.
test.each(["/assets/index-B1x.js", "/config.json", "/index.html", "/missing.png"])(
  "the file %s is left alone",
  (uri) => {
    expect(rewrite(uri)).toBe(uri);
  },
);
