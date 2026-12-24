import { Link } from "@tanstack/react-router";

import { Badge } from "@/shared/ui/badge";

import type { ClaimSummary } from "../hooks/use-claims";
import { STATE_NAMES } from "./state-names";

export function ClaimsTable({ claims }: { claims: readonly ClaimSummary[] }) {
  return (
    <table className="w-full text-left text-sm">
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
          <tr key={claim.id} className="border-b">
            <th scope="row" className="py-3 pr-4 font-mono font-medium">
              <Link to="/" search={{ open: claim.id }} className="underline underline-offset-4">
                {claim.claimNumber}
              </Link>
            </th>
            <td className="py-3 pr-4">
              {claim.policyholderName ?? (
                <span className="text-muted-foreground">Not known yet</span>
              )}
            </td>
            <td className="py-3">
              <Badge variant="secondary">{STATE_NAMES[claim.state]}</Badge>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
