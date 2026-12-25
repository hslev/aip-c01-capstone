// Where a sign-in began, so that it can end there: Cognito itself only ever comes back
// to "/". Kept for this tab only, as a path and query.

const STORAGE_KEY = "return-path";

// What Cognito adds to "/" on its way back. The code and the state are never stored.
const SIGN_IN_ANSWER = ["code", "state", "error"] as const;

export function isSignInAnswer({ searchParams }: URL): boolean {
  return SIGN_IN_ANSWER.some((name) => searchParams.has(name));
}

// The path and query of a place on this site, else null. Parsed as the browser would,
// because "/\evil.example" and "/<tab>/evil.example" lead away too.
function pathOnSite(stored: string, origin: string): string | null {
  const url = stored.startsWith("/") ? URL.parse(stored, origin) : null;
  if (url === null || url.origin !== origin || isSignInAnswer(url)) {
    return null;
  }
  // "/.//evil.example" is on this site, but its path alone would lead away.
  return url.pathname.startsWith("//") ? null : url.pathname + url.search;
}

export function createReturnPath({ origin, storage }: { origin: string; storage: Storage }) {
  return {
    // After a sign-in that failed on its way back, the earlier place still counts.
    remember: (url: URL): void => {
      if (!isSignInAnswer(url)) {
        storage.setItem(STORAGE_KEY, url.pathname + url.search);
      }
    },
    // Works once.
    take: (): string | null => {
      const stored = storage.getItem(STORAGE_KEY);
      storage.removeItem(STORAGE_KEY);
      return stored === null ? null : pathOnSite(stored, origin);
    },
  };
}
