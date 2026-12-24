import { Link } from "@tanstack/react-router";

import { Badge } from "@/shared/ui/badge";

import { type ClaimDetail, useClaim } from "../hooks/use-claim";
import type { ApiFailure, ClaimId } from "../hooks/use-claims";
import { ClaimFieldsTable } from "./claim-fields-table";
import { failureText, OVERDUE_TEXT, WAKING_TEXT } from "./failure-text";
import { STATE_NAMES } from "./state-names";

// The id comes from the address bar, so a malformed one is as wrong as an unknown one.
function openingFailureText(failure: ApiFailure): string {
  return failureText(failure.kind === "InvalidInput" ? { kind: "NotFound" } : failure);
}

// The Claim Number is the page's heading, but no bigger than the way back beside it.
function Breadcrumb({ current }: { current: string }) {
  return (
    <nav aria-label="Breadcrumb">
      <ol className="flex items-center gap-2 text-sm">
        <li>
          <Link to="/" className="underline underline-offset-4">
            My Claims
          </Link>
        </li>
        <li aria-hidden>›</li>
        <li>
          <h1 aria-current="page" className="font-semibold">
            {current}
          </h1>
        </li>
      </ol>
    </nav>
  );
}

function progressText({ state }: ClaimDetail): string {
  return state === "opened"
    ? "Waiting for the Proof of Loss to arrive…"
    : "Extracting the fields from the Proof of Loss… This page updates by itself.";
}

// One Claim: its state and every field known so far, to read only.
export function ClaimPage({ id, pollMs }: { id: ClaimId; pollMs?: number | undefined }) {
  const { claim, failure, isLoading, isWaiting, isBeingRead, isOverdue } = useClaim(id, { pollMs });

  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-4">
        <Breadcrumb current={claim?.claimNumber ?? "Claim"} />
        {claim !== undefined && <Badge variant="secondary">{STATE_NAMES[claim.state]}</Badge>}
      </div>
      {/* Always there, so a screen reader announces each change of its text. */}
      <output className="text-sm empty:hidden">
        {isLoading && (isWaiting ? WAKING_TEXT : "Loading the Claim…")}
        {claim !== undefined && isBeingRead && progressText(claim)}
        {isOverdue && OVERDUE_TEXT}
      </output>
      {failure !== null && (
        <p role="alert" className="text-destructive">
          {openingFailureText(failure)}
        </p>
      )}
      {claim !== undefined && claim.fields.length > 0 && <ClaimFieldsTable fields={claim.fields} />}
    </section>
  );
}
