import type { WebSocketRoute } from "@playwright/test";

import { signIn } from "./claims-steps";
import { CLAIM_ID, serveFakeClaims } from "./fake-claims-server";
import { useFakeCognito } from "./fake-cognito";
import { expect, test } from "./fixtures";

// The deployed site's WebSocket: a real one opens under the production CSP, and a fake
// one shows what the page does with a message.

// Nothing answers here. That the browser made the connection at all shows that the CSP
// lets it: the fixture fails the test otherwise.
test("the page may open the WebSocket on its own origin, without the token in its URL", async ({
  page,
}) => {
  await useFakeCognito(page);
  await serveFakeClaims(page);
  const opened = page.waitForEvent("websocket");

  await signIn(page);

  const socket = await opened;
  expect(socket.url()).toBe(`wss://${new URL(page.url()).host}/ws`);
});

test("a Claim fills in when the socket says that it changed", async ({ page }) => {
  await useFakeCognito(page);
  const server = await serveFakeClaims(page, { isExtracting: true });
  const sockets: WebSocketRoute[] = [];
  await page.routeWebSocket("**/ws", (socket) => {
    sockets.push(socket);
  });
  await signIn(page);
  await expect(page.getByRole("heading", { name: "My Claims" })).toBeVisible();
  await page.goto(`/?open=${CLAIM_ID}`);
  await expect(page.getByText(/^Extracting the fields/u)).toBeVisible();
  await expect.poll(() => sockets.length).toBeGreaterThan(0);

  server.finishExtraction();
  for (const socket of sockets) {
    socket.send(
      JSON.stringify({ type: "claim.changed", claim_id: CLAIM_ID, state: "awaiting_review" }),
    );
  }

  await expect(page.getByLabel("Policyholder", { exact: true })).toHaveValue("Pat Holder");
  const [subprotocol, token] = sockets.at(-1)?.protocols() ?? [];
  expect(subprotocol).toBe("capstone.v1");
  expect(token?.split(".")).toHaveLength(3);
});
