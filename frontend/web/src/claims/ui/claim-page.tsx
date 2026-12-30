import { Link, useSearch } from "@tanstack/react-router";
import { type ReactNode, useEffect, useRef } from "react";

import { type ClaimDetail, useClaim } from "../hooks/use-claim";
import { useReviewProgress } from "../hooks/use-review";
import type { ApiFailure, ClaimId, ClaimSummary } from "../hooks/use-claims";
import { AttachDocument } from "./attach-document";
import { ClaimFieldsTable } from "./claim-fields-table";
import { ClaimReview } from "./claim-review";
import { DuplicateHint } from "./duplicate-hint";
import { failureText, WAKING_TEXT } from "./failure-text";
import { PrototypeSettlement } from "./prototype-settlement";
import { LifecyclePath, stepsBeforeReviewed } from "./prototype-settlement/lifecycle";

// The id comes from the address bar, so a malformed one is as wrong as an unknown one.
function openingFailureText(failure: ApiFailure): string {
  return failureText(failure.kind === "InvalidInput" ? { kind: "NotFound" } : failure);
}

// The Claim Number is the page's heading, but no bigger than the way back beside it.
// It takes the focus once the Claim has arrived: the page changed without a page load,
// and that is how a screen reader learns of it, and the keyboard starts from here.
function Breadcrumb({ claimNumber }: { claimNumber: string | undefined }) {
  const ref = useRef<HTMLHeadingElement>(null);
  const isKnown = claimNumber !== undefined;
  useEffect(() => {
    if (isKnown) {
      ref.current?.focus();
    }
  }, [isKnown]);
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
          <h1 ref={ref} tabIndex={-1} aria-current="page" className="font-semibold outline-none">
            {claimNumber ?? "Claim"}
          </h1>
        </li>
      </ol>
    </nav>
  );
}

function progressText({ state }: ClaimDetail): string {
  return state === "opened"
    ? "Waiting for the Proof of Loss to arrive… If it was never sent, replace it."
    : "Extracting the fields from the Proof of Loss… This page updates by itself.";
}

type OnReviewed = (claim: ClaimSummary) => void;

function BeforeReview({ claim: { fields, likelyDuplicate } }: { claim: ClaimDetail }) {
  return (
    <>
      {likelyDuplicate !== null && (
        <div className="rounded-md border p-3 text-sm">
          <DuplicateHint duplicate={likelyDuplicate} />
        </div>
      )}
      {fields.length > 0 && <ClaimFieldsTable fields={fields} />}
    </>
  );
}

// What there is to see or do depends on how far the Claim has come.
function ClaimContent({ claim, onReviewed }: { claim: ClaimDetail; onReviewed: OnReviewed }) {
  switch (claim.state) {
    case "awaiting_review":
      // A Review of another document starts from the beginning.
      return <ClaimReview key={claim.uploadId} claim={claim} onReviewed={onReviewed} />;
    case "reviewed":
      // PROTOTYPE (#161): the settlement joins the reviewed fields.
      return <PrototypeSettlement claim={claim} />;
    case "opened":
    case "extracting":
      return <BeforeReview claim={claim} />;
    default:
      return claim.state satisfies never;
  }
}

// The API takes a document only in these states.
function takesDocument({ state }: ClaimDetail): boolean {
  return state === "opened" || state === "awaiting_review";
}

// One Claim: its state, and its fields to read or to review.
export function ClaimPage({
  id,
  pager,
  onReviewed,
}: {
  id: ClaimId;
  pager: ReactNode;
  onReviewed: OnReviewed;
}) {
  const { claim, failure, isLoading, isWaiting, isBeingRead } = useClaim(id);
  const progressOf = useReviewProgress();
  const { variant }: { variant?: string } = useSearch({ strict: false });

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-4">
        <Breadcrumb claimNumber={claim?.claimNumber} />
        <div className="ml-auto">{pager}</div>
        {claim !== undefined && takesDocument(claim) && (
          <AttachDocument key={claim.id} claim={claim} />
        )}
      </div>
      {/* PROTOTYPE (#161): a Reviewed Claim has the same path, to click on. */}
      {claim !== undefined && claim.state !== "reviewed" && (
        <LifecyclePath steps={stepsBeforeReviewed(claim, variant ?? "A", progressOf(claim.id))} />
      )}
      {/* Always there, so a screen reader announces each change of its text. */}
      <output className="text-sm empty:hidden">
        {isLoading && (isWaiting ? WAKING_TEXT : "Loading the Claim…")}
        {claim !== undefined && isBeingRead && progressText(claim)}
      </output>
      {failure !== null && (
        <p role="alert" className="text-destructive">
          {openingFailureText(failure)}
        </p>
      )}
      {claim !== undefined && <ClaimContent claim={claim} onReviewed={onReviewed} />}
    </section>
  );
}
