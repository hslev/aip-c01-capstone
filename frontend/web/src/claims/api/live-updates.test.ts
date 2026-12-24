import { afterEach, expect, test } from "bun:test";
import { waitFor } from "@testing-library/react";

import { listenForChanges, type LiveUpdatesOptions } from "./live-updates";

const URL_OF_SITE = "wss://site.example/ws";
const MESSAGE = {
  type: "claim.changed",
  claim_id: "0197a3b0-0000-7000-8000-000000000001",
  state: "awaiting_review",
};

// The browser's end of a connection, driven by the test in place of the server.
class FakeSocket extends EventTarget {
  isClosed = false;

  readonly url: string;
  readonly protocols: readonly string[];

  constructor(url: string, protocols: readonly string[]) {
    super();
    this.url = url;
    this.protocols = protocols;
  }

  close(): void {
    this.isClosed = true;
    this.dispatchEvent(new Event("close"));
  }

  open(): void {
    this.dispatchEvent(new Event("open"));
  }

  say(data: unknown): void {
    this.dispatchEvent(new MessageEvent("message", { data }));
  }
}

let stopLast = (): void => {};

afterEach(() => {
  stopLast();
  showTab(true);
});

function showTab(isVisible: boolean): void {
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    value: isVisible ? "visible" : "hidden",
  });
  document.dispatchEvent(new Event("visibilitychange"));
}

function listen(options: Partial<LiveUpdatesOptions> = {}) {
  const sockets: FakeSocket[] = [];
  const heard = { count: 0 };
  const stop = listenForChanges(
    () => {
      heard.count += 1;
    },
    {
      url: URL_OF_SITE,
      idToken: () => Promise.resolve(`token-${sockets.length + 1}`),
      openSocket: (url, protocols) => {
        const socket = new FakeSocket(url, protocols);
        sockets.push(socket);
        return socket;
      },
      waitMs: () => 1,
      ...options,
    },
  );
  stopLast = stop;
  const nth = async (count: number): Promise<FakeSocket> => {
    await waitFor(() => {
      expect(sockets).toHaveLength(count);
    });
    const socket = sockets.at(-1);
    if (socket === undefined) {
      throw new Error("no connection was opened");
    }
    return socket;
  };
  return { sockets, heard, stop, nth };
}

// A URL ends up in histories and logs. A subprotocol is the only other thing a page can
// send along.
test("the token travels as a subprotocol and never in the address", async () => {
  const { nth } = listen();

  const socket = await nth(1);

  expect(socket.url).toBe(URL_OF_SITE);
  expect(socket.protocols).toEqual(["capstone.v1", "token-1"]);
});

test("a message that a Claim changed is heard, and anything else is not", async () => {
  const { nth, heard } = listen();
  const socket = await nth(1);
  socket.open();
  const before = heard.count;

  socket.say("not JSON");
  socket.say(JSON.stringify({ ...MESSAGE, type: "claim.exploded" }));
  socket.say(JSON.stringify({ message: "Internal server error", requestId: "x" }));
  expect(heard.count).toBe(before);

  socket.say(JSON.stringify(MESSAGE));
  expect(heard.count).toBe(before + 1);
});

// API Gateway ends every connection after two hours, and an idle one after ten minutes.
// What happened in between is only known to the API.
test("a connection that ends is opened again, with a fresh token, and counts as news", async () => {
  const { nth, heard } = listen();
  const first = await nth(1);
  first.open();
  first.close();

  const second = await nth(2);
  const before = heard.count;
  second.open();

  expect(second.protocols).toEqual(["capstone.v1", "token-2"]);
  expect(heard.count).toBe(before + 1);
});

// Every connection that opens makes the page ask again, and that keeps the database
// awake. Nobody looks at a tab in the background.
test("a hidden tab stays disconnected until somebody looks at it", async () => {
  const { sockets, nth } = listen();
  const first = await nth(1);
  first.open();
  showTab(false);
  first.close();

  await Bun.sleep(20);
  expect(sockets).toHaveLength(1);

  showTab(true);
  await nth(2);
});

// The server refuses a role that isn't an Adjuster's without saying so.
test("every attempt that fails makes the next one wait longer", async () => {
  const waits: number[] = [];
  const { nth } = listen({
    waitMs: (failures) => {
      waits.push(failures);
      return 1;
    },
  });
  const first = await nth(1);
  first.close();
  const second = await nth(2);
  second.close();
  await nth(3);

  expect(waits).toEqual([0, 1]);
});

test("without a session there is no connection, and a later one is found", async () => {
  let asked = 0;
  const { nth } = listen({
    idToken: () => {
      asked += 1;
      if (asked === 1) {
        return Promise.reject(new Error("the session can't be checked"));
      }
      return Promise.resolve(asked === 2 ? null : "token");
    },
  });

  await nth(1);

  expect(asked).toBe(3);
});

test("who stops listening is disconnected for good", async () => {
  const { sockets, stop, nth } = listen();
  const socket = await nth(1);

  stop();

  expect(socket.isClosed).toBe(true);
  showTab(true);
  await Bun.sleep(20);
  expect(sockets).toHaveLength(1);
});
