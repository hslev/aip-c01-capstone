// Before any schema is built, in whichever chunk this module lands: see zod-setup.ts.
import "@/zod-setup";
import {
  type ClaimDetail as ClaimDetailAnswer,
  type ClaimState,
  type FieldDecision,
  FieldKey,
  OpenClaimByFormRequest,
  Region,
} from "@capstone/api-client";
import { z } from "zod";

import { createApiContext, type FieldProblem } from "@/shared/api";
import type { Pdf } from "@/shared/pdf";

// The typed interface the claims feature reads and changes server data through.
// The HTTP implementation serves the deployed site; the in-memory fake backs
// tests and demo mode.

// A branded string: a PolicyId (or any plain string) can't be passed as a
// ClaimId. Zod's brand makes parsing the only way to get one, never a cast.
const ClaimIdSchema = z.string().min(1).brand<"ClaimId">();
export type ClaimId = z.infer<typeof ClaimIdSchema>;

export function claimId(raw: string): ClaimId {
  return ClaimIdSchema.parse(raw);
}

const UploadIdSchema = z.string().min(1).brand<"UploadId">();
// One document sent for a Claim. Replacing the document means another one of these.
export type UploadId = z.infer<typeof UploadIdSchema>;

export function uploadId(raw: string): UploadId {
  return UploadIdSchema.parse(raw);
}

export type { ClaimState, FieldDecision, FieldKey, Region };

// Every field of the Proof of Loss, in the order of the form.
export const FIELD_KEYS: readonly FieldKey[] = FieldKey.options;

// Every Region a Claim can be in, as the API lists them.
export const REGIONS: readonly Region[] = Region.options;

// Another Claim with the same policy number and date of loss. It may be somebody
// else's, so there is no id to open it by.
export type LikelyDuplicate = { readonly claimNumber: string; readonly opener: string };

export type ClaimSummary = {
  readonly id: ClaimId;
  readonly claimNumber: string;
  readonly state: ClaimState;
  // null until the Proof of Loss has been read.
  readonly policyholderName: string | null;
  readonly likelyDuplicate: LikelyDuplicate | null;
};

// What one source says about one field of the Proof of Loss.
export type ClaimField = {
  readonly field: FieldKey;
  readonly origin: "extraction" | "form";
  // As it stands on the page or was typed; null if it isn't there.
  readonly raw: string | null;
  // The same in one spelling; null if `raw` makes no sense for this field.
  readonly normalised: string | null;
  // From 0 to 1; null if nothing had to be read.
  readonly confidence: number | null;
  // Where it stands in the document; more than one if it is spread out.
  readonly boxes: readonly PageBox[];
};

// A place in a document, in fractions of the page (0 to 1) from the top left.
export type PageBox = {
  // From 1, as a reader counts pages.
  readonly page: number;
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
};

// What the Review said about one field.
export type ReviewedField = {
  readonly field: FieldKey;
  readonly decision: "accept" | "correct";
  // null for a field that is meant to be blank.
  readonly value: string | null;
};

// Fields that contradict each other. A hint; it keeps nobody from submitting.
export type ClaimWarning = {
  readonly check: ClaimDetailAnswer["warnings"][number]["check"];
  readonly fields: readonly FieldKey[];
};

export type ExtractionFailure = NonNullable<ClaimDetailAnswer["extraction_failure"]>;

// The Adjuster's word on each field. One left out is still undecided.
export type ReviewDecisions = { readonly [field in FieldKey]?: FieldDecision | undefined };

export type ClaimDetail = ClaimSummary & {
  // The document that counts, from the moment somebody asked to send it; null for a
  // Claim opened by form that has none yet.
  readonly uploadId: UploadId | null;
  // Every field known so far, in the order of the form.
  readonly fields: readonly ClaimField[];
  // Empty until the Claim is Reviewed.
  readonly reviewed: readonly ReviewedField[];
  // The ones no Claim can go on without, by the API's own rules.
  readonly requiredFields: readonly FieldKey[];
  readonly warnings: readonly ClaimWarning[];
  // Why the document couldn't be read, if it couldn't.
  readonly extractionFailure: ExtractionFailure | null;
  // The fields were read, but no copy without personal details could be made.
  readonly hasRedactionFailed: boolean;
  // Whether `getDocument` has something to show.
  readonly hasDocument: boolean;
};

// A finished Review, as an Adjuster sends it.
export type ReviewSubmission = {
  // The document they looked at: a Review of a replaced one is refused.
  readonly uploadId: UploadId | null;
  readonly decisions: ReviewDecisions;
  // They have checked the Likely Duplicate, if there is one.
  readonly isDuplicateAcknowledged: boolean;
};

// Permission to send one document straight to storage.
export type UploadGrant = {
  readonly uploadId: UploadId;
  readonly url: string;
  readonly fields: Readonly<Record<string, string>>;
};

export const LARGEST_DOCUMENT_BYTES = 10 * 1024 * 1024;

export type ClaimPage = {
  readonly claims: readonly ClaimSummary[];
  // Pass it to `listClaims` for the next page; null on the last one.
  readonly nextCursor: string | null;
};

// What an Adjuster types to open a Claim. Build one with `parseClaimDetails`.
export type ClaimDetails = {
  readonly policyNumber: string;
  // YYYY-MM-DD: a calendar date, without a time zone to shift it.
  readonly dateOfLoss: string;
  readonly region: Region;
};

export function toOpenClaimRequest(details: {
  policyNumber: string;
  dateOfLoss: string;
  region: string;
}) {
  return {
    opened_by: "form",
    policy_number: details.policyNumber,
    date_of_loss: details.dateOfLoss,
    region: details.region,
  } as const;
}

// Checks typed details by the API's own schema, so the form and the server agree.
// Problems have the shape of the server's, so one place turns both into messages.
export function parseClaimDetails(
  typed: Parameters<typeof toOpenClaimRequest>[0],
): { ok: true; details: ClaimDetails } | { ok: false; problems: readonly FieldProblem[] } {
  const parsed = OpenClaimByFormRequest.safeParse(toOpenClaimRequest(typed));
  if (parsed.success) {
    const { policy_number: policyNumber, date_of_loss: dateOfLoss, region } = parsed.data;
    return { ok: true, details: { policyNumber, dateOfLoss, region } };
  }
  const problems = parsed.error.issues.map(({ path, code }) => ({
    path: `/${path.join("/")}`,
    code,
  }));
  return { ok: false, problems };
}

// Every method that asks for something rejects only with an ApiError.
export type ClaimsApi = {
  // The caller's own Claims, newest first; null asks for the first page.
  readonly listClaims: (cursor: string | null) => Promise<ClaimPage>;
  // Safe to repeat with the same key: it opens one Claim.
  readonly openClaimByForm: (
    details: ClaimDetails,
    idempotencyKey: string,
  ) => Promise<ClaimSummary>;
  // Opens a Claim for a document the caller sends next. Safe to repeat with the
  // same key: it answers with the same Claim and a new grant.
  readonly openClaimByUpload: (
    idempotencyKey: string,
  ) => Promise<{ readonly claim: ClaimSummary; readonly grant: UploadGrant }>;
  // Permission to send a (new) Proof of Loss for a Claim that is open already. An
  // earlier one stops counting at once. Rejects with Conflict while a document is being
  // read, and once the Claim is Reviewed. Safe to repeat with the same key.
  readonly attachDocument: (id: ClaimId, idempotencyKey: string) => Promise<UploadGrant>;
  // `onProgress` hears how much has been sent, from 0 to 1.
  readonly uploadDocument: (
    grant: UploadGrant,
    document: File,
    onProgress: (sent: number) => void,
  ) => Promise<void>;
  readonly getClaim: (id: ClaimId) => Promise<ClaimDetail>;
  // The Claim's Proof of Loss, ready to show places of it.
  readonly getDocument: (id: ClaimId) => Promise<Pdf>;
  // Rejects with InvalidInput and `/fields/<field>` for each field in the way, and
  // with Conflict if the Claim doesn't await a Review of that document (any more).
  readonly submitReview: (id: ClaimId, review: ReviewSubmission) => Promise<ClaimSummary>;
  // Calls back whenever one of the caller's Claims may have changed, until the function
  // it returns is called. It doesn't say what changed: ask for that.
  readonly onClaimsChanged: (onNews: () => void) => () => void;
};

export const { ApiProvider: ClaimsApiProvider, useApi: useClaimsApi } =
  createApiContext<ClaimsApi>("claims");
