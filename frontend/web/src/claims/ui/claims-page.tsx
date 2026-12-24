import { useState } from "react";

import { Button } from "@/shared/ui/button";

import { useClaims } from "../hooks/use-claims";
import { ClaimsTable } from "./claims-table";
import { failureText, WAKING_TEXT } from "./failure-text";
import { NewClaimDialog } from "./new-claim-dialog";

type ClaimsList = ReturnType<typeof useClaims>;

function ClaimsListView({ list }: { list: ClaimsList }) {
  return (
    <>
      {list.failure !== null && (
        <p role="alert" className="text-destructive">
          {failureText(list.failure)}
        </p>
      )}
      {list.claims?.length === 0 && <p>You have no claims yet.</p>}
      {list.claims !== undefined && list.claims.length > 0 && <ClaimsTable claims={list.claims} />}
      {list.hasOlder && (
        <Button
          variant="outline"
          className="self-start"
          disabled={list.isLoadingOlder}
          onClick={list.loadOlder}
        >
          Show older Claims
        </Button>
      )}
    </>
  );
}

// The page an Adjuster lands on after signing in.
export function ClaimsPage() {
  const list = useClaims();
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [openedNumber, setOpenedNumber] = useState<string | null>(null);

  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">My Claims</h1>
        {list.failure?.kind !== "Forbidden" && (
          <Button
            onClick={() => {
              setIsDialogOpen(true);
            }}
          >
            New Claim
          </Button>
        )}
      </div>
      {/* Always there, so a screen reader announces each change of its text. */}
      <output className="text-sm empty:hidden">
        {list.isLoading && (list.isWaiting ? WAKING_TEXT : "Loading your claims…")}
        {openedNumber !== null && `${openedNumber} is open and assigned to you.`}
      </output>
      <ClaimsListView list={list} />
      {isDialogOpen && (
        <NewClaimDialog
          onClose={() => {
            setIsDialogOpen(false);
          }}
          onOpened={(claim) => {
            setIsDialogOpen(false);
            setOpenedNumber(claim.claimNumber);
          }}
        />
      )}
    </section>
  );
}
