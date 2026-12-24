import { expect, test } from "bun:test";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { type ClaimsApi, createFakeClaimsApi } from "@/claims";

import { failWith } from "../../../test/api-failure";
import { renderClaims } from "../../../test/render-claims";

function pdf(content: BlobPart = "%PDF-1.7", name = "claim.pdf"): File {
  return new File([content], name, { type: "application/pdf", lastModified: 1 });
}

async function openUploadTab(): Promise<HTMLElement> {
  fireEvent.click(await screen.findByRole("button", { name: "New Claim" }));
  const dialog = await screen.findByRole("dialog", { name: "New Claim" });
  // Radix changes tabs on mouse down, not on click.
  fireEvent.mouseDown(within(dialog).getByRole("tab", { name: "Upload a Proof of Loss" }));
  return dialog;
}

async function choose(dialog: HTMLElement, document: File): Promise<void> {
  const input = await within(dialog).findByLabelText(/^Choose a Proof of Loss/u);
  fireEvent.change(input, { target: { files: [document] } });
}

// The slice's main path: from a file to its fields without another click.
test("an Adjuster uploads a Proof of Loss and lands on its fields", async () => {
  const router = renderClaims(createFakeClaimsApi({ readsUntilExtracted: 3 }));

  await choose(await openUploadTab(), pdf());

  expect(await screen.findByText(/CLM-\d{4}-000001 is open\. Extracting…/u)).toBeDefined();
  expect(await screen.findByRole("heading", { name: /CLM-\d{4}-000001/u })).toBeDefined();
  expect(router.state.location.search).toHaveProperty("open");
  expect(screen.getByRole("row", { name: /^Policyholder/u }).textContent).toContain(
    "Marisol Vance",
  );
  expect(screen.queryByRole("dialog")).toBeNull();
});

// Storage would refuse these too, but only after a Claim was opened for them.
test.each([
  [new File(["png"], "photo.png", { type: "image/png" }), /isn't a PDF/u],
  [pdf(""), /is empty/u],
  [pdf(new Uint8Array(10 * 1024 * 1024 + 1)), /larger than 10 MB/u],
] as const)("a file that can't be a Proof of Loss opens no Claim (%#)", async (file, reason) => {
  renderClaims(createFakeClaimsApi());
  const dialog = await openUploadTab();

  await choose(dialog, file);

  expect((await within(dialog).findByRole("alert")).textContent).toMatch(reason);
  fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
  expect(await screen.findByText("You have no claims yet.")).toBeDefined();
});

// The Claim is open once the first call succeeds, so a failed upload has to go on
// with that one, also when the Adjuster picks the file again instead.
test("trying again continues the same Claim, another file opens another", async () => {
  const keys: string[] = [];
  const fake = createFakeClaimsApi();
  const failing: ClaimsApi = {
    ...fake,
    openClaimByUpload: (key) => {
      keys.push(key);
      return fake.openClaimByUpload(key);
    },
    uploadDocument: failWith({ kind: "UpstreamFailed" }),
  };
  renderClaims(failing);
  const dialog = await openUploadTab();

  await choose(dialog, pdf());
  fireEvent.click(await within(dialog).findByRole("button", { name: "Try again" }));
  await waitFor(() => {
    expect(keys).toHaveLength(2);
  });
  await choose(dialog, pdf());
  await waitFor(() => {
    expect(keys).toHaveLength(3);
  });
  await choose(dialog, pdf("%PDF-1.7", "other.pdf"));
  await waitFor(() => {
    expect(keys).toHaveLength(4);
  });
  await within(dialog).findByRole("button", { name: "Try again" });

  expect(new Set(keys.slice(0, 3)).size).toBe(1);
  expect(keys[3]).not.toBe(keys[0]);
});

// If only the answer to the upload got lost, sending it again would be for nothing.
test("a document that has already arrived isn't sent twice", async () => {
  const fake = createFakeClaimsApi({ readsUntilExtracted: 1000 });
  let uploads = 0;
  renderClaims({
    ...fake,
    uploadDocument: async (...upload) => {
      uploads += 1;
      await fake.uploadDocument(...upload);
      return failWith({ kind: "UpstreamFailed" })();
    },
  });
  const dialog = await openUploadTab();
  await choose(dialog, pdf());

  fireEvent.click(await within(dialog).findByRole("button", { name: "Try again" }));

  expect(await screen.findByText(/is open\. Extracting…/u)).toBeDefined();
  expect(uploads).toBe(1);
});
