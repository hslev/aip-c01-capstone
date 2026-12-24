import { expect, test } from "bun:test";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { type ClaimsApi, createFakeClaimsApi, type FakeClaim } from "@/claims";

import { failWith } from "../../../test/api-failure";
import { renderClaims } from "../../../test/render-claims";

const CLAIM: FakeClaim = {
  id: "claim-1",
  claimNumber: "CLM-2026-000007",
  state: "awaiting_review",
  policyholderName: "Marisol Vance",
};
const FORM_CLAIM: FakeClaim = { ...CLAIM, state: "opened", policyholderName: null };
const PDF = new File(["%PDF-1.7"], "claim.pdf", { type: "application/pdf", lastModified: 1 });

async function openDialog(name: string): Promise<HTMLElement> {
  fireEvent.click(await screen.findByRole("button", { name }));
  return screen.findByRole("dialog", { name });
}

async function choose(dialog: HTMLElement): Promise<void> {
  const input = await within(dialog).findByLabelText(/^Choose a Proof of Loss/u);
  fireEvent.change(input, { target: { files: [PDF] } });
}

// A Claim opened by form had no way on to a Review before.
test("a Claim opened by form gets its Proof of Loss and can then be reviewed", async () => {
  renderClaims(createFakeClaimsApi({ claims: [FORM_CLAIM] }), { url: "/?open=claim-1" });

  await choose(await openDialog("Attach a Proof of Loss"));

  expect(await screen.findByRole("button", { name: "Submit review" })).toBeDefined();
  expect(screen.queryByRole("dialog")).toBeNull();
});

// The decisions were about the old document. Carrying them over would accept values
// that nobody has seen.
test("replacing the document starts the Review again", async () => {
  renderClaims(createFakeClaimsApi({ claims: [CLAIM], readsUntilExtracted: 2 }), {
    url: "/?open=claim-1",
  });
  fireEvent.click(await screen.findByRole("button", { name: "Accept Phone" }));
  expect(screen.getByText(/^1 of 21 reviewed/u)).toBeDefined();

  const dialog = await openDialog("Replace the Proof of Loss");
  expect(within(dialog).getByText(/is lost/u)).toBeDefined();
  await choose(dialog);

  expect(await screen.findByText(/^Extracting the fields/u)).toBeDefined();
  expect(screen.queryByRole("button", { name: "Replace the Proof of Loss" })).toBeNull();
  expect(await screen.findByText(/^0 of 21 reviewed/u)).toBeDefined();
});

// The page keeps an opened document in memory. Showing the old one beside the new
// values would mislead exactly the person who has to check them.
test("the new document is shown after a replacement, not the old one", async () => {
  const fake = createFakeClaimsApi({ claims: [CLAIM] });
  let reads = 0;
  renderClaims(
    {
      ...fake,
      // Nothing is drawn: the test DOM has no canvas worth the time.
      getDocument: () => {
        reads += 1;
        return Promise.resolve({ pageCount: 1, draw: () => Promise.resolve() });
      },
    },
    { url: "/?open=claim-1" },
  );
  fireEvent.click(await screen.findByRole("button", { name: "Email" }));
  await screen.findByRole("figure");

  await choose(await openDialog("Replace the Proof of Loss"));
  await waitFor(() => {
    // Not `toBeNull`: its failure message would print the whole page, for seconds.
    expect(screen.queryAllByRole("figure")).toHaveLength(0);
  });
  fireEvent.click(await screen.findByRole("button", { name: "Email" }));
  await screen.findByRole("figure");

  expect(reads).toBe(2);
});

// An unreadable document is the likeliest reason to send another one.
test("a failed extraction offers another document", async () => {
  const claim = { ...CLAIM, fields: [], extractionFailure: "not_a_proof_of_loss" } as const;
  renderClaims(createFakeClaimsApi({ claims: [claim] }), { url: "/?open=claim-1" });

  expect(await screen.findByText(/Replace the document, or fill in/u)).toBeDefined();
  await choose(await openDialog("Replace the Proof of Loss"));

  expect(await screen.findByLabelText("Email")).toHaveProperty(
    "value",
    "marisol.vance@example.com",
  );
});

test("a Claim that is Reviewed takes no other document", async () => {
  renderClaims(createFakeClaimsApi({ claims: [{ ...CLAIM, state: "reviewed" }] }), {
    url: "/?open=claim-1",
  });

  expect(await screen.findByText("Reviewed")).toBeDefined();
  expect(screen.queryByRole("button", { name: /Proof of Loss/u })).toBeNull();
});

// Asking for the upload has already moved the Claim back to Opened, so the page behind
// the dialog changes. The dialog has to stay, with the way to go on.
test("a failed upload can be tried again under the same key", async () => {
  const keys: string[] = [];
  const fake = createFakeClaimsApi({ claims: [CLAIM] });
  let isStorageAway = true;
  const api: ClaimsApi = {
    ...fake,
    attachDocument: (id, key) => {
      keys.push(key);
      return fake.attachDocument(id, key);
    },
    uploadDocument: (...upload) => {
      if (isStorageAway) {
        isStorageAway = false;
        return failWith({ kind: "UpstreamFailed" })();
      }
      return fake.uploadDocument(...upload);
    },
  };
  renderClaims(api, { url: "/?open=claim-1" });
  const dialog = await openDialog("Replace the Proof of Loss");
  await choose(dialog);

  expect(await screen.findByText(/^Waiting for the Proof of Loss/u)).toBeDefined();
  fireEvent.click(await within(dialog).findByRole("button", { name: "Try again" }));

  expect(await screen.findByText("Awaiting Review")).toBeDefined();
  expect(keys).toHaveLength(2);
  expect(new Set(keys).size).toBe(1);
});

// The answer to the upload got lost. Sending it again would start another run.
test("a document that has already arrived isn't sent twice", async () => {
  const fake = createFakeClaimsApi({ claims: [FORM_CLAIM], readsUntilExtracted: 1000 });
  let uploads = 0;
  const lookLate = Promise.withResolvers<undefined>();
  renderClaims(
    {
      ...fake,
      // The page learns of the new state only after the second try.
      getClaim: async (id) => {
        if (uploads > 0) {
          await lookLate.promise;
        }
        return fake.getClaim(id);
      },
      uploadDocument: async (...upload) => {
        uploads += 1;
        await fake.uploadDocument(...upload);
        return failWith({ kind: "UpstreamFailed" })();
      },
    },
    { url: "/?open=claim-1" },
  );
  const dialog = await openDialog("Attach a Proof of Loss");
  await choose(dialog);
  fireEvent.click(await within(dialog).findByRole("button", { name: "Try again" }));
  lookLate.resolve(undefined);

  expect(await screen.findByText(/^Extracting the fields/u)).toBeDefined();
  await waitFor(() => {
    expect(screen.queryAllByRole("dialog")).toHaveLength(0);
  });
  expect(uploads).toBe(1);
});
