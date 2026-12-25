import { Link } from "@tanstack/react-router";
import { cn } from "cn";
import { useEffect, useRef } from "react";

import { Badge } from "@/shared/ui/badge";

import type { ClaimId, ClaimSummary } from "../hooks/use-claims";
import { FIELD_KEYS, useReviewProgress } from "../hooks/use-review";
import { STATE_NAMES } from "./state-names";

// The whole row leads to the Claim: the link's own `after` box covers it, so there is
// one link to tab to, and it still opens in a new tab. The box hangs on the first cell and
// is as wide as the table, less a finished row's border. It can't hang on the row: in
// Safari a `relative` row holds nothing, and the box covered the whole page.
function Row({
  claim,
  decidedCount,
  isFinished,
}: {
  claim: ClaimSummary;
  decidedCount: number;
  isFinished: boolean;
}) {
  return (
    <tr
      className={cn(
        "border-b hover:outline-2 hover:outline-ring",
        isFinished && "border-l-4 border-l-primary",
      )}
    >
      <th
        scope="row"
        className={cn("relative py-3 pr-4 font-mono font-medium", isFinished && "pl-3")}
      >
        <Link
          to="/"
          search={{ open: claim.id }}
          data-claim={claim.id}
          className="underline underline-offset-4 after:absolute after:inset-y-0 after:left-0 after:w-[calc(100cqw-4px)]"
        >
          {claim.claimNumber}
        </Link>
      </th>
      <td className="py-3 pr-4">
        {claim.policyholderName ?? <span className="text-muted-foreground">Not known yet</span>}
      </td>
      <td className="py-3">
        <Badge variant="secondary">{STATE_NAMES[claim.state]}</Badge>
        {claim.state === "awaiting_review" && decidedCount > 0 && (
          <span className="ml-2 text-xs tabular-nums">
            {`In progress ${decidedCount}/${FIELD_KEYS.length}`}
          </span>
        )}
        {isFinished && <span className="ml-2 text-xs">Just now, by you</span>}
        {claim.likelyDuplicate !== null && (
          <span className="ml-2 text-xs">
            {`Likely Duplicate of ${claim.likelyDuplicate.claimNumber}`}
          </span>
        )}
      </td>
    </tr>
  );
}

// `lastOpened` is where the Adjuster comes from, and gets the focus. `finished` is the
// Claim whose Review they have just submitted.
export function ClaimsTable({
  claims,
  lastOpened,
  finished,
}: {
  claims: readonly ClaimSummary[];
  lastOpened: ClaimId | undefined;
  finished: ClaimId | undefined;
}) {
  const progressOf = useReviewProgress();
  const ref = useRef<HTMLTableElement>(null);
  // Back in the list, the keyboard goes on where it left, not at the top of the page.
  useEffect(() => {
    if (lastOpened !== undefined) {
      const links = ref.current?.querySelectorAll<HTMLElement>("[data-claim]") ?? [];
      [...links].find(({ dataset }) => dataset["claim"] === lastOpened)?.focus();
    }
  }, [lastOpened]);

  return (
    <div className="@container">
      <table ref={ref} className="w-full text-left text-sm">
        <thead className="border-b text-muted-foreground">
          <tr>
            <th scope="col" className="py-2 pr-4 font-medium">
              Claim
            </th>
            <th scope="col" className="py-2 pr-4 font-medium">
              Policyholder
            </th>
            <th scope="col" className="py-2 font-medium">
              State
            </th>
          </tr>
        </thead>
        <tbody>
          {claims.map((claim) => (
            <Row
              key={claim.id}
              claim={claim}
              decidedCount={progressOf(claim.id)}
              isFinished={claim.id === finished}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
