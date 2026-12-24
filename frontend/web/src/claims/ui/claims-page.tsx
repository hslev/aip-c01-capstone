import { type ComponentProps, useState } from "react";

import { Button } from "@/shared/ui/button";

import { type ClaimId, type ClaimSummary, useClaims } from "../hooks/use-claims";
import { useLiveUpdates } from "../hooks/use-live-updates";
import { useReviewKeysSetting } from "../hooks/use-review-keys-setting";
import { type ReviewQueue, reviewQueue, useReviewKeys } from "../hooks/use-review-queue";
import { ClaimPage } from "./claim-page";
import { ClaimsTable } from "./claims-table";
import { failureText, WAKING_TEXT } from "./failure-text";
import { NewClaimDialog } from "./new-claim-dialog";
import { ReviewPager } from "./review-pager";
import { type ReviewMessage, ReviewToast } from "./review-toast";

type ClaimsList = ReturnType<typeof useClaims>;

function ClaimsListView({
  list,
  ...marks
}: { list: ClaimsList } & Pick<ComponentProps<typeof ClaimsTable>, "lastOpened" | "finished">) {
  return (
    <>
      {list.failure !== null && (
        <p role="alert" className="text-destructive">
          {failureText(list.failure)}
        </p>
      )}
      {list.claims?.length === 0 && <p>You have no claims yet.</p>}
      {list.claims !== undefined && list.claims.length > 0 && (
        <ClaimsTable claims={list.claims} {...marks} />
      )}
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

export type ClaimsPageProps = {
  // The Claim the address names (`?open=`), or none for the list.
  openClaim: ClaimId | undefined;
  onOpenClaim: (id: ClaimId) => void;
  onShowList: () => void;
};

// The Claim that was open last, also while the list is on the screen.
function useLastOpened(openClaim: ClaimId | undefined): ClaimId | undefined {
  const [lastOpened, setLastOpened] = useState(openClaim);
  if (openClaim !== undefined && openClaim !== lastOpened) {
    setLastOpened(openClaim);
  }
  return openClaim ?? lastOpened;
}

// What follows a submitted Review: a message, and the next Claim that awaits one, or the
// list after the last.
function useFinishedReview(
  { next }: ReviewQueue,
  { onOpenClaim, onShowList }: Pick<ClaimsPageProps, "onOpenClaim" | "onShowList">,
) {
  const [message, setMessage] = useState<ReviewMessage | null>(null);
  // Outlasts the message, which is gone after a moment.
  const [finished, setFinished] = useState<ClaimId | undefined>();
  return {
    message,
    finished,
    moveOn: (claim: ClaimSummary) => {
      setMessage({ claim, hasNext: next !== undefined });
      setFinished(claim.id);
      if (next === undefined) {
        onShowList();
      } else {
        onOpenClaim(next);
      }
    },
    dismiss: () => {
      setMessage(null);
    },
  };
}

// Where an Adjuster lands after signing in: their Claims, or the open one.
export function ClaimsPage({ openClaim, onOpenClaim, onShowList }: ClaimsPageProps) {
  const { claims } = useClaims();
  // The list arrives only for an Adjuster, and only they may listen.
  useLiveUpdates({ isOn: claims !== undefined });
  const queue = reviewQueue(claims ?? [], openClaim);
  const lastOpened = useLastOpened(openClaim);
  const { message, finished, moveOn, dismiss } = useFinishedReview(queue, {
    onOpenClaim,
    onShowList,
  });
  const open = (id: ClaimId | undefined) => {
    if (id !== undefined) {
      onOpenClaim(id);
    }
  };
  const keys = useReviewKeysSetting();
  useReviewKeys(queue, {
    areOn: keys.areOn,
    onOpen: open,
    onLeave: openClaim === undefined ? null : onShowList,
  });

  return (
    <>
      {openClaim === undefined ? (
        <MyClaims
          lastOpened={lastOpened}
          // Until another Claim is opened.
          finished={finished === lastOpened ? finished : undefined}
          onOpenClaim={onOpenClaim}
        />
      ) : (
        <ClaimPage
          // The key drops everything of the Claim that was open before.
          key={openClaim}
          id={openClaim}
          pager={<ReviewPager queue={queue} keys={keys} onOpen={open} />}
          onReviewed={moveOn}
        />
      )}
      <ReviewToast message={message} onDismiss={dismiss} />
    </>
  );
}

type MyClaimsProps = {
  lastOpened: ClaimId | undefined;
  finished: ClaimId | undefined;
  onOpenClaim: (id: ClaimId) => void;
};

function MyClaims({ onOpenClaim, ...marks }: MyClaimsProps) {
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
      <ClaimsListView list={list} {...marks} />
      {isDialogOpen && (
        <NewClaimDialog
          onClose={() => {
            setIsDialogOpen(false);
          }}
          onOpened={(claim) => {
            setIsDialogOpen(false);
            setOpenedNumber(claim.claimNumber);
          }}
          onExtracted={onOpenClaim}
        />
      )}
    </section>
  );
}
