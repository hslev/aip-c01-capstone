import { useEffect } from "react";

// While there is work that exists in this tab only, the browser asks before the tab is
// closed or reloaded. It doesn't ask when somebody moves about inside the page.
export function useLeaveWarning(hasWork: boolean): void {
  useEffect(() => {
    if (!hasWork) {
      return undefined;
    }
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    globalThis.addEventListener("beforeunload", warn);
    return () => {
      globalThis.removeEventListener("beforeunload", warn);
    };
  }, [hasWork]);
}
