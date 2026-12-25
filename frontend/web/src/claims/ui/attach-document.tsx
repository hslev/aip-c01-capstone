import { useState } from "react";

import { Button } from "@/shared/ui/button";
import { Dialog } from "@/shared/ui/dialog";

import type { ClaimDetail } from "../hooks/use-claim";
import { useAttachDocument } from "../hooks/use-send-document";
import { SendDocument } from "./upload-document";

function AttachDialog({
  title,
  claim,
  onClose,
}: {
  title: string;
  claim: ClaimDetail;
  onClose: () => void;
}) {
  const sending = useAttachDocument(claim);
  return (
    <Dialog title={title} onClose={onClose}>
      {claim.state === "awaiting_review" && (
        <p className="mb-4 text-sm">
          The new document is read from the start. The present one is kept, but it no longer counts,
          and what you have decided in this Review is lost.
        </p>
      )}
      <SendDocument sending={sending} onSent={onClose} />
    </Dialog>
  );
}

// Sends a Proof of Loss for a Claim that is open already: the first one of a Claim
// opened by form, or another one for a wrong or unreadable document. It has to outlive
// a change of the Claim's state: asking for the upload already moves it to Opened, and
// if sending then fails, the Adjuster tries again in the same dialog.
export function AttachDocument({ claim }: { claim: ClaimDetail }) {
  const [isOpen, setIsOpen] = useState(false);
  const title = claim.uploadId === null ? "Attach a Proof of Loss" : "Replace the Proof of Loss";
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        onClick={() => {
          setIsOpen(true);
        }}
      >
        {title}
      </Button>
      {isOpen && (
        <AttachDialog
          title={title}
          claim={claim}
          onClose={() => {
            setIsOpen(false);
          }}
        />
      )}
    </>
  );
}
