import { useEffect, useId, useState } from "react";

import { Button } from "@/shared/ui/button";

import { useClaim } from "../hooks/use-claim";
import type { ApiFailure, ClaimId, ClaimSummary } from "../hooks/use-claims";
import {
  type DocumentProblem,
  type DocumentSending,
  problemOf,
  useUploadClaim,
} from "../hooks/use-send-document";
import { failureText, OVERDUE_TEXT, WAKING_TEXT } from "./failure-text";

const PROBLEM_TEXT: Record<DocumentProblem, string> = {
  not_a_pdf: "This isn't a PDF. Choose the Proof of Loss as a PDF file.",
  empty: "This file is empty. Choose another one.",
  too_large: "This file is larger than 10 MB. Choose a smaller one.",
};

function uploadFailureText(failure: ApiFailure): string {
  return failure.kind === "InvalidInput"
    ? "This file can't be accepted. Choose another PDF of at most 10 MB."
    : failureText(failure);
}

// A file input takes a dropped file by itself, so it lies invisibly over the whole
// area, and keyboard and screen reader get the browser's own control.
function Dropzone({
  describedBy,
  onDocument,
}: {
  describedBy: string;
  onDocument: (document: File) => void;
}) {
  return (
    <label className="relative rounded-lg border border-dashed p-8 text-center text-sm font-medium has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50">
      Choose a Proof of Loss, or drop it here
      <input
        type="file"
        accept="application/pdf"
        aria-describedby={describedBy}
        className="absolute inset-0 cursor-pointer opacity-0"
        onChange={(event) => {
          const document = event.currentTarget.files?.[0];
          if (document !== undefined) {
            onDocument(document);
          }
          // So that choosing the same file again counts as a change.
          event.currentTarget.value = "";
        }}
      />
    </label>
  );
}

function ChooseDocument({
  document,
  failure,
  onDocument,
}: {
  // The last one chosen, and why sending it failed.
  document: File | null;
  failure: ApiFailure | null;
  onDocument: (document: File) => void;
}) {
  const helpId = useId();
  const problem = document === null ? null : problemOf(document);
  return (
    <div className="flex flex-col gap-4">
      <Dropzone describedBy={helpId} onDocument={onDocument} />
      <p id={helpId} className="text-sm text-muted-foreground">
        One PDF of at most 10 MB and 5 pages.
      </p>
      {problem !== null && (
        <p role="alert" className="text-sm text-destructive">
          {PROBLEM_TEXT[problem]}
        </p>
      )}
      {document !== null && problem === null && failure !== null && (
        <div className="flex items-center justify-between gap-4">
          <p role="alert" className="text-sm text-destructive">
            {uploadFailureText(failure)}
          </p>
          <Button
            variant="outline"
            onClick={() => {
              onDocument(document);
            }}
          >
            Try again
          </Button>
        </div>
      )}
    </div>
  );
}

function UploadProgress({
  name,
  sent,
  isWaiting,
}: {
  name: string | undefined;
  sent: number;
  isWaiting: boolean;
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-2 text-sm">
      <label htmlFor={id}>Uploading {name}</label>
      <progress id={id} className="w-full" max={1} value={sent} />
      <output className="text-muted-foreground">{isWaiting && WAKING_TEXT}</output>
    </div>
  );
}

// Choose a document and send it. Whoever holds `sending` decides what it is for.
export function SendDocument({
  sending: { send, sent, failure, isSending, isWaiting },
  onSent,
}: {
  sending: Pick<DocumentSending, "send" | "sent" | "failure" | "isSending" | "isWaiting">;
  onSent?: () => void;
}) {
  const [document, setDocument] = useState<File | null>(null);
  if (isSending) {
    return <UploadProgress name={document?.name} sent={sent} isWaiting={isWaiting} />;
  }
  return (
    <ChooseDocument
      document={document}
      failure={failure}
      onDocument={(chosen) => {
        setDocument(chosen);
        if (problemOf(chosen) === null) {
          send(chosen, onSent);
        }
      }}
    />
  );
}

// Waits until the fields are there, then says so once.
function ExtractionProgress({
  opened: { id, claimNumber },
  onExtracted,
  pollMs,
}: {
  opened: ClaimSummary;
  onExtracted: (id: ClaimId) => void;
  pollMs: number | undefined;
}) {
  const { claim, failure, isOverdue } = useClaim(id, { pollMs });
  const isExtracted = claim?.state === "awaiting_review";

  useEffect(() => {
    if (isExtracted) {
      onExtracted(id);
    }
  }, [isExtracted, id, onExtracted]);

  return (
    <div className="flex flex-col gap-2 text-sm">
      <output className="font-medium">
        {claimNumber} is open. {isOverdue ? OVERDUE_TEXT : "Extracting…"}
      </output>
      {failure !== null && (
        <p role="alert" className="text-destructive">
          {failureText(failure)}
        </p>
      )}
      <p className="text-muted-foreground">
        Reading takes about half a minute. You can close this window: the Claim is in My Claims.
      </p>
    </div>
  );
}

export type UploadDocumentProps = {
  // The fields are ready to read.
  onExtracted: (id: ClaimId) => void;
  pollMs?: number | undefined;
};

// Opens a Claim by its Proof of Loss: choose, send, wait for the fields.
export function UploadDocument({ onExtracted, pollMs }: UploadDocumentProps) {
  const { target: opened, ...sending } = useUploadClaim();
  return opened === null ? (
    <SendDocument sending={sending} />
  ) : (
    <ExtractionProgress opened={opened} onExtracted={onExtracted} pollMs={pollMs} />
  );
}
