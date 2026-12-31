import type { ClaimState } from "../hooks/use-claims";

// The Claim Lifecycle's own names (docs/contexts/claims-handling/GLOSSARY.md).
export const STATE_NAMES: Record<ClaimState, string> = {
  opened: "Opened",
  extracting: "Extracting",
  awaiting_review: "Awaiting Review",
  reviewed: "Reviewed",
  settlement_proposed: "Settlement Proposed",
};
