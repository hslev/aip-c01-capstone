import { ApiError } from "@/shared/api";
import type { Caller, CallerId } from "@/shared/auth";

import {
  type ClaimDetail,
  type ClaimDetails,
  type ClaimField,
  claimId,
  type ClaimId,
  type ClaimsApi,
  type ClaimState,
  type ClaimSummary,
  type FieldKey,
  type UploadGrant,
  type UploadId,
  uploadId,
} from "./claims-api";
import { boxOnLine, createFakeDocument } from "./fake-document";
import { reviewFields } from "./fake-review";
import { createFakeSettlements } from "./fake-settlement";

const DEFAULT_PAGE_SIZE = 50;

// A made-up Proof of Loss, with one amount nobody can read: [field, as written, read as, confidence].
const READ_FIELDS: readonly (readonly [FieldKey, string | null, string | null, number])[] = [
  ["policy_number", "FL90417263", "FL90417263", 0.98],
  ["policyholder_name", "Marisol Vance", "Marisol Vance", 0.97],
  ["property_street", "1184 Mangrove Quay Lane", "1184 Mangrove Quay Lane", 0.96],
  ["property_city", "Fort Myers", "Fort Myers", 0.97],
  ["property_state", "FL", "FL", 0.99],
  ["property_zip", "33901", "33901", 0.98],
  ["phone", null, null, 0.31],
  ["email", "marisol.vance@example.com", "marisol.vance@example.com", 0.74],
  ["date_of_loss", "09/28/2026", "2026-09-28", 0.95],
  ["cause_of_loss", "Overflow of inland or tidal waters", "overflow_of_waters", 0.91],
  ["building_type", "Residential single-family dwelling", "single_family", 0.93],
  ["occupancy", "Owner-occupied (principal residence)", "principal_residence", 0.92],
  ["coverage_a.amount_of_coverage", "$250,000.00", "250000.00", 0.97],
  ["coverage_a.deductible", "$1,250.00", "1250.00", 0.96],
  ["coverage_a.amount_claimed", "$48,310.55", "48310.55", 0.94],
  ["coverage_b.amount_of_coverage", "$100,000.00", "100000.00", 0.97],
  ["coverage_b.deductible", "$1,250.00", "1250.00", 0.96],
  ["coverage_b.amount_claimed", "$12,4?0.00", null, 0.42],
  ["net_amount_claimed", "$60,790.55", "60790.55", 0.93],
  ["signature_present", "true", "true", 0.99],
  ["date_signed", "10/19/2026", "2026-10-19", 0.95],
];

export const EXTRACTED_FIELDS: readonly ClaimField[] = READ_FIELDS.map(
  ([field, raw, normalised, confidence], line) => ({
    field,
    origin: "extraction",
    raw,
    normalised,
    confidence,
    boxes: raw === null ? [] : [boxOnLine(line)],
  }),
);

function typedFields({ policyNumber, dateOfLoss, region }: ClaimDetails): readonly ClaimField[] {
  const typed = [
    ["policy_number", policyNumber],
    ["property_state", region],
    ["date_of_loss", dateOfLoss],
  ] as const;
  return typed.map(([field, value]) => ({
    field,
    origin: "form",
    raw: value,
    normalised: value,
    confidence: null,
    boxes: [],
  }));
}

function withoutDocument({ fields }: ClaimDetail): readonly ClaimField[] {
  return fields.filter(({ origin }) => origin === "form");
}

const NOTHING_KNOWN = {
  uploadId: null,
  fields: [],
  reviewed: [],
  requiredFields: [
    "policy_number",
    "policyholder_name",
    "property_state",
    "date_of_loss",
    "net_amount_claimed",
  ],
  warnings: [],
  extractionFailure: null,
  hasRedactionFailed: false,
  hasDocument: false,
  likelyDuplicate: null,
} as const satisfies Partial<ClaimDetail>;

// A Claim beyond extraction has the fields of the made-up document, unless given.
export type FakeClaim = Omit<ClaimSummary, "id" | "likelyDuplicate"> &
  Partial<Omit<ClaimDetail, "id">> & {
    id: string;
    // The id of the Adjuster it belongs to. Counts only for a fake with a `caller`.
    owner?: CallerId;
  };

const UNREAD: ReadonlySet<ClaimState> = new Set(["opened", "extracting"]);
// Where the API takes a document.
const TAKES_DOCUMENT: ReadonlySet<ClaimState> = new Set(["opened", "awaiting_review"]);

function detailOf({ id, ...claim }: Omit<FakeClaim, "owner">): ClaimDetail {
  const isRead = !UNREAD.has(claim.state);
  const document = { uploadId: uploadId(`upload-of-${id}`), fields: EXTRACTED_FIELDS };
  return {
    ...NOTHING_KNOWN,
    ...(isRead && { ...document, hasDocument: true }),
    ...claim,
    id: claimId(id),
  };
}

// The Claims themselves, newest first. Shows a caller only their own.
function createStore(claims: readonly FakeClaim[], caller: Caller | undefined) {
  // Beside the Claims, because the real API never says whose a Claim is.
  const owners = new Map<ClaimId, CallerId | undefined>();
  let all: readonly ClaimDetail[] = claims.map(({ owner, ...claim }) => {
    owners.set(claimId(claim.id), owner);
    return detailOf(claim);
  });
  const idsByKey = new Map<string, ClaimId>();

  function isVisible({ id }: ClaimDetail): boolean {
    return caller === undefined || owners.get(id) === caller.id;
  }

  function find(id: ClaimId): ClaimDetail {
    const claim = all.find((c) => c.id === id && isVisible(c));
    if (claim === undefined) {
      throw new ApiError({ kind: "NotFound" });
    }
    return claim;
  }

  return {
    list: () => all.filter(isVisible),
    find,
    change: (id: ClaimId, changes: Partial<ClaimDetail>): void => {
      all = all.map((c) => (c.id === id ? { ...c, ...changes } : c));
    },
    openOnce: (idempotencyKey: string, details: Partial<ClaimDetail>): ClaimDetail => {
      const earlier = idsByKey.get(idempotencyKey);
      if (earlier !== undefined) {
        return find(earlier);
      }
      const sequence = String(all.length + 1).padStart(6, "0");
      const opened: ClaimDetail = {
        ...NOTHING_KNOWN,
        id: claimId(crypto.randomUUID()),
        claimNumber: `CLM-${new Date().getUTCFullYear()}-${sequence}`,
        state: "opened",
        policyholderName: null,
        ...details,
      };
      idsByKey.set(idempotencyKey, opened.id);
      owners.set(opened.id, caller?.id);
      all = [opened, ...all];
      return opened;
    },
  };
}

// Reads each uploaded document for `readMs` and tells whoever listens when it is done.
function createReader(store: ReturnType<typeof createStore>, readMs: number) {
  const listeners = new Set<() => void>();
  return {
    // Also right after somebody starts to listen, as a real connection does when it opens:
    // nobody told them about what was read before.
    onDone: (listener: () => void) => {
      listeners.add(listener);
      queueMicrotask(() => {
        if (listeners.has(listener)) {
          listener();
        }
      });
      return () => {
        listeners.delete(listener);
      };
    },
    receive: (id: ClaimId): void => {
      store.change(id, { state: "extracting" });
      setTimeout(() => {
        store.change(id, {
          state: "awaiting_review",
          policyholderName: "Marisol Vance",
          fields: [...withoutDocument(store.find(id)), ...EXTRACTED_FIELDS],
          hasDocument: true,
        });
        for (const onNews of listeners) {
          onNews();
        }
      }, readMs);
    },
  };
}

function newUploadId(): UploadId {
  return uploadId(crypto.randomUUID());
}

// Hands out permissions to send a document, for a new Claim or one that is open already.
function createUploadDesk(store: ReturnType<typeof createStore>) {
  const grantsByKey = new Map<string, UploadGrant>();

  function attach(id: ClaimId, idempotencyKey: string): UploadGrant {
    const earlier = grantsByKey.get(idempotencyKey);
    if (earlier !== undefined) {
      return earlier;
    }
    const claim = store.find(id);
    if (!TAKES_DOCUMENT.has(claim.state)) {
      throw new ApiError({ kind: "Conflict" });
    }
    const grant = { uploadId: newUploadId(), url: id, fields: {} };
    store.change(id, {
      ...NOTHING_KNOWN,
      state: "opened",
      policyholderName: null,
      uploadId: grant.uploadId,
      fields: withoutDocument(claim),
    });
    grantsByKey.set(idempotencyKey, grant);
    return grant;
  }

  return {
    attach,
    open: (idempotencyKey: string) => {
      const granted = newUploadId();
      const claim = store.openOnce(idempotencyKey, { uploadId: granted });
      const grant = { uploadId: claim.uploadId ?? granted, url: claim.id, fields: {} };
      return { claim: toSummary(claim), grant };
    },
  };
}

async function refuse(): Promise<never> {
  return Promise.reject(new ApiError({ kind: "Forbidden" }));
}

// What anybody but an Adjuster gets. The real WebSocket refuses them too, so they hear nothing.
const REFUSING_API: ClaimsApi = {
  listClaims: refuse,
  openClaimByForm: refuse,
  openClaimByUpload: refuse,
  attachDocument: refuse,
  uploadDocument: refuse,
  getClaim: refuse,
  getDocument: refuse,
  submitReview: refuse,
  getSettlement: refuse,
  replaceSettlementSheet: refuse,
  onClaimsChanged: () => () => {},
};

type FakeClaimsOptions = {
  claims?: readonly FakeClaim[];
  pageSize?: number;
  readMs?: number;
  caller?: Caller;
};

function createAnsweringApi({
  claims = [],
  pageSize = DEFAULT_PAGE_SIZE,
  readMs = 10,
  caller,
}: FakeClaimsOptions): ClaimsApi {
  const store = createStore(claims, caller);
  const documents = createReader(store, readMs);
  const uploads = createUploadDesk(store);

  return {
    listClaims: (cursor) => {
      const all = store.list();
      const start = cursor === null ? 0 : all.findIndex((c) => c.id === cursor) + 1;
      const page = all.slice(start, start + pageSize).map(toSummary);
      const hasMore = start + pageSize < all.length;
      return Promise.resolve({
        claims: page,
        nextCursor: hasMore ? (page.at(-1)?.id ?? null) : null,
      });
    },
    openClaimByForm: (details, idempotencyKey) =>
      Promise.resolve(toSummary(store.openOnce(idempotencyKey, { fields: typedFields(details) }))),
    openClaimByUpload: (idempotencyKey) => Promise.resolve(uploads.open(idempotencyKey)),
    attachDocument: async (id, idempotencyKey) =>
      Promise.resolve(uploads.attach(id, idempotencyKey)),
    uploadDocument: (grant, _document, onProgress) => {
      const id = claimId(grant.url);
      onProgress(1);
      documents.receive(id);
      return Promise.resolve();
    },
    // Async, so an unknown id rejects instead of throwing.
    getClaim: async (id) => Promise.resolve(store.find(id)),
    getDocument: async (id) => Promise.resolve(createFakeDocument(store.find(id).fields)),
    submitReview: async (id, review) => {
      const reviewed = reviewFields(store.find(id), review);
      store.change(id, { state: "reviewed", reviewed });
      return Promise.resolve(toSummary(store.find(id)));
    },
    ...createFakeSettlements(store.find),
    onClaimsChanged: documents.onDone,
  };
}

// In-memory claims api for component tests, the faked Playwright journeys and
// demo mode (#33): fakes instead of request interception, so no MSW. `claims`
// are the Claims already there, newest first. An uploaded document has been read
// after `readMs`. With a `caller`, the api's own access rules apply; without one,
// nothing is checked.
export function createFakeClaimsApi(options: FakeClaimsOptions = {}): ClaimsApi {
  const { caller } = options;
  return caller === undefined || caller.role === "adjuster"
    ? createAnsweringApi(options)
    : REFUSING_API;
}

function toSummary({
  id,
  claimNumber,
  state,
  policyholderName,
  likelyDuplicate,
}: ClaimDetail): ClaimSummary {
  return { id, claimNumber, state, policyholderName, likelyDuplicate };
}
