// Before the generated schemas are built: see zod-setup.ts.
import "@/zod-setup";
import { ClaimChangedV1 } from "@capstone/api-client";

// As contracts.claims_handling.live says it. The server answers with this one, never
// with the token.
const SUBPROTOCOL = "capstone.v1";

const FIRST_WAIT_MS = 1000;
// A user whom the server refuses would otherwise ask all day.
const LONGEST_WAIT_MS = 300_000;
// A connection that lasted this long was a good one, so the next wait is short again.
const GOOD_CONNECTION_MS = 60_000;

type Socket = Pick<WebSocket, "addEventListener" | "close">;

export type LiveUpdatesOptions = {
  readonly url: string;
  readonly idToken: () => Promise<string | null>;
  // Injectable so tests can be the server.
  readonly openSocket?: (url: string, protocols: string[]) => Socket;
  readonly waitMs?: (failures: number) => number;
};

// Up to twice as long after each failure, and never the same for everyone.
function backOff(failures: number): number {
  const longest = Math.min(FIRST_WAIT_MS * 2 ** failures, LONGEST_WAIT_MS);
  return longest * (0.5 + Math.random() / 2);
}

function saysClaimChanged(data: unknown): boolean {
  try {
    return typeof data === "string" && ClaimChangedV1.safeParse(JSON.parse(data)).success;
  } catch {
    return false;
  }
}

type OpenSocket = NonNullable<LiveUpdatesOptions["openSocket"]>;

// One connection, until `onEnd`, which also comes after an attempt that failed.
function openConnection(
  { url, token, openSocket }: { url: string; token: string; openSocket: OpenSocket },
  { onNews, onEnd }: { onNews: () => void; onEnd: (end: { wasGood: boolean }) => void },
): Socket {
  let openedAt = Number.POSITIVE_INFINITY;
  // A page can't set a header on a WebSocket, so the token is a subprotocol. It mustn't
  // be in the URL, which logs and histories keep.
  const socket = openSocket(url, [SUBPROTOCOL, token]);
  socket.addEventListener("open", () => {
    openedAt = Date.now();
    onNews();
  });
  socket.addEventListener("message", ({ data }) => {
    if (saysClaimChanged(data)) {
      onNews();
    }
  });
  socket.addEventListener("close", () => {
    onEnd({ wasGood: Date.now() - openedAt > GOOD_CONNECTION_MS });
  });
  return socket;
}

// Runs `attempt` again after a while, or once somebody comes back to the tab: nobody
// looks at a hidden one, and each connection makes the page ask the API again.
function createRetry(attempt: () => void, waitMs: (failures: number) => number) {
  let timer: ReturnType<typeof setTimeout> | null = null;
  let failures = 0;

  const attemptIfWaiting = (): void => {
    if (timer !== null && document.visibilityState === "visible") {
      clearTimeout(timer);
      timer = null;
      attempt();
    }
  };
  const onVisibility = (): void => {
    failures = 0;
    attemptIfWaiting();
  };
  document.addEventListener("visibilitychange", onVisibility);

  return {
    later: ({ wasGood }: { wasGood: boolean }): void => {
      failures = wasGood ? 0 : failures;
      timer = setTimeout(attemptIfWaiting, waitMs(failures));
      failures += 1;
    },
    stop: (): void => {
      document.removeEventListener("visibilitychange", onVisibility);
      if (timer !== null) {
        clearTimeout(timer);
      }
    },
  };
}

// Keeps one connection to the site's WebSocket and calls `onNews` whenever a Claim may
// have changed: when a message says so, and whenever a connection opens, because nobody
// told this page about what happened before. Returns how to stop.
export function listenForChanges(
  onNews: () => void,
  {
    url,
    idToken,
    openSocket = (to, protocols) => new WebSocket(to, protocols),
    waitMs = backOff,
  }: LiveUpdatesOptions,
): () => void {
  let isStopped = false;
  let socket: Socket | null = null;

  const connect = async (): Promise<void> => {
    const token = await idToken().catch(() => null);
    if (isStopped) {
      return;
    }
    if (token === null) {
      retry.later({ wasGood: false });
      return;
    }
    socket = openConnection(
      { url, token, openSocket },
      {
        onNews,
        onEnd: (end) => {
          socket = null;
          if (!isStopped) {
            retry.later(end);
          }
        },
      },
    );
  };
  const retry = createRetry(() => void connect(), waitMs);

  void connect();
  return () => {
    isStopped = true;
    retry.stop();
    socket?.close();
  };
}
