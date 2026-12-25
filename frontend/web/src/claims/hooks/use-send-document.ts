import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { failureOf } from "@/shared/api";

import {
  type ClaimDetail,
  LARGEST_DOCUMENT_BYTES,
  type UploadGrant,
  useClaimsApi,
} from "../api/claims-api";
import { useReviewDraft } from "../state/review-drafts";
import { CLAIMS_QUERY_KEY } from "./use-claims";

export type DocumentProblem = "not_a_pdf" | "empty" | "too_large";

// Checked before anything is opened or sent. Storage enforces type and size again,
// and the pipeline looks into the file.
export function problemOf(document: File): DocumentProblem | null {
  if (document.type !== "application/pdf") {
    return "not_a_pdf";
  }
  if (document.size === 0) {
    return "empty";
  }
  return document.size > LARGEST_DOCUMENT_BYTES ? "too_large" : null;
}

// Choosing a file again makes a new File, so its identity alone won't do.
function isSameFile(a: File, b: File): boolean {
  return a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;
}

type Attempt = { readonly document: File; readonly idempotencyKey: string };

// What a document is sent for, and the permission to send it: null if it has arrived
// already and only the answer got lost.
type Beginning<T> = { readonly target: T; readonly grant: UploadGrant | null };

// Asks for permission and sends one document, as one step the user sees. `begin` gets an
// idempotency key that stays the same for the same document, so trying it again goes on
// where the last attempt stopped.
function useSendDocument<T>(begin: (idempotencyKey: string) => Promise<Beginning<T>>) {
  const api = useClaimsApi();
  const queryClient = useQueryClient();
  const lastAttempt = useRef<Attempt | null>(null);
  const [sent, setSent] = useState(0);
  const mutation = useMutation({
    mutationFn: async ({ document, idempotencyKey }: Attempt) => {
      const { target, grant } = await begin(idempotencyKey);
      if (grant !== null) {
        await api.uploadDocument(grant, document, setSent);
      }
      return target;
    },
    // Also after a failure: the Claim may be open without its document.
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: CLAIMS_QUERY_KEY });
    },
  });
  return {
    // `onSent` isn't called after whoever sent it has left.
    send: (document: File, onSent?: () => void) => {
      const last = lastAttempt.current;
      const idempotencyKey =
        last !== null && isSameFile(last.document, document)
          ? last.idempotencyKey
          : crypto.randomUUID();
      const attempt = { document, idempotencyKey };
      lastAttempt.current = attempt;
      setSent(0);
      mutation.mutate(attempt, { onSuccess: () => onSent?.() });
    },
    // From 0 to 1.
    sent,
    // What it was sent for, once it has arrived.
    target: mutation.data ?? null,
    failure: mutation.isError ? failureOf(mutation.error) : null,
    isSending: mutation.isPending,
    // Failed at least once and trying again by itself.
    isWaiting: mutation.isPending && mutation.failureCount > 0,
  };
}

export type DocumentSending = ReturnType<typeof useSendDocument>;

// Opens a Claim and sends its Proof of Loss. A second try continues the Claim that was
// opened before, with a new grant, instead of opening another.
export function useUploadClaim() {
  const api = useClaimsApi();
  return useSendDocument(async (idempotencyKey) => {
    const { claim, grant } = await api.openClaimByUpload(idempotencyKey);
    // Any later state means that the document arrived.
    return { target: claim, grant: claim.state === "opened" ? grant : null };
  });
}

// Sends a (new) Proof of Loss for a Claim that is open already.
export function useAttachDocument(claim: Pick<ClaimDetail, "id" | "uploadId">) {
  const api = useClaimsApi();
  const { discard } = useReviewDraft(claim);
  return useSendDocument(async (idempotencyKey) => {
    const grant = await api.attachDocument(claim.id, idempotencyKey);
    // From here on the old document doesn't count, nor what was decided about it.
    discard();
    const { uploadId, state } = await api.getClaim(claim.id);
    const hasArrived = uploadId === grant.uploadId && state !== "opened";
    return { target: claim.id, grant: hasArrived ? null : grant };
  });
}
