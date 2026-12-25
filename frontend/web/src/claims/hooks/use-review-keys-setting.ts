import { useState } from "react";
import { z } from "zod";

const STORAGE_KEY = "claims:review-keys";
const Setting = z.enum(["on", "off"]);

export type ReviewKeysSetting = {
  readonly areOn: boolean;
  readonly toggle: () => void;
};

// Whether j and k move between the Claims. A page that reacts to single letters must let
// people turn that off (WCAG 2.1.4). It is a matter of the person and their browser, not
// of the Claim, so it stays in localStorage.
export function useReviewKeysSetting(): ReviewKeysSetting {
  const [setting, setSetting] = useState(
    () => Setting.safeParse(localStorage.getItem(STORAGE_KEY)).data ?? "on",
  );
  return {
    areOn: setting === "on",
    toggle: () => {
      const next = setting === "on" ? "off" : "on";
      localStorage.setItem(STORAGE_KEY, next);
      setSetting(next);
    },
  };
}
