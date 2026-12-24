import type { ApiFailure } from "../hooks/use-claims";

export const WAKING_TEXT = "The system is waking up. This can take up to half a minute.";

// A failed run doesn't show in the Claim's state, so this is all there is to say.
export const OVERDUE_TEXT =
  "Reading the Proof of Loss is taking longer than it should. Reload the page to look again.";

// What went wrong and what the Adjuster can do about it.
export function failureText({ kind }: ApiFailure): string {
  switch (kind) {
    case "Forbidden":
      return "Only Adjusters can work on Claims, and your account has another role. Ask your administrator if that's wrong.";
    case "SignedOut":
      return "Your session has ended. Reload the page to sign in again.";
    case "Unavailable":
      return "The system isn't answering right now. Try again in a minute.";
    case "Conflict":
      return "This is already in progress. Try again in a few seconds.";
    case "InvalidInput":
      return "Some of these details can't be accepted. Check them and try again.";
    case "NotFound":
      return "This doesn't exist, or it isn't yours.";
    case "UpstreamFailed":
    case "Unexpected":
      return "Something went wrong on our side. Try again.";
    default:
      return kind satisfies never;
  }
}
