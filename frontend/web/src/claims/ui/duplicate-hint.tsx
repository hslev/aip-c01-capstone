import type { LikelyDuplicate } from "../hooks/use-claims";

// A name to ask, not a link: the other Claim may be a colleague's.
export function DuplicateHint({
  id,
  duplicate: { claimNumber, opener },
}: {
  id?: string;
  duplicate: LikelyDuplicate;
}) {
  return (
    <p id={id}>
      <strong>Likely Duplicate:</strong> {claimNumber}, opened by {opener}, has the same policy
      number and date of loss.
    </p>
  );
}
