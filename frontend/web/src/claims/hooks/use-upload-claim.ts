import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { failureOf } from "@/shared/api";

import { LARGEST_DOCUMENT_BYTES, useClaimsApi } from "../api/claims-api";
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

// Opens a Claim and sends its Proof of Loss, as one step the user sees. Trying the
// same document again keeps the idempotency key, so it continues the Claim that was
// opened before, with a new grant, instead of opening another.
export function useUploadClaim() {
  const api = useClaimsApi();
  const queryClient = useQueryClient();
  const lastAttempt = useRef<Attempt | null>(null);
  const [sent, setSent] = useState(0);
  const mutation = useMutation({
    mutationFn: async ({ document, idempotencyKey }: Attempt) => {
      const { claim, grant } = await api.openClaimByUpload(idempotencyKey);
      // Any later state means that the document arrived and only the answer got lost.
      if (claim.state === "opened") {
        await api.uploadDocument(grant, document, setSent);
      }
      return claim;
    },
    // Also after a failure: the Claim may be open without its document.
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: CLAIMS_QUERY_KEY });
    },
  });
  return {
    upload: (document: File) => {
      const last = lastAttempt.current;
      const idempotencyKey =
        last !== null && isSameFile(last.document, document)
          ? last.idempotencyKey
          : crypto.randomUUID();
      const attempt = { document, idempotencyKey };
      lastAttempt.current = attempt;
      setSent(0);
      mutation.mutate(attempt);
    },
    // From 0 to 1.
    sent,
    // The Claim, once its document has arrived.
    uploaded: mutation.data ?? null,
    failure: mutation.isError ? failureOf(mutation.error) : null,
    isUploading: mutation.isPending,
    // Failed at least once and trying again by itself.
    isWaiting: mutation.isPending && mutation.failureCount > 0,
  };
}
