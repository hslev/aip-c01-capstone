import { expect, test } from "bun:test";
import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";

import { claimId, type ClaimsApi, createFakeClaimsApi, type FakeClaim } from "@/claims";

import { renderClaims } from "../../../test/render-claims";

function awaiting(number: number, claim: Partial<FakeClaim> = {}): FakeClaim {
  return {
    id: `claim-${number}`,
    claimNumber: `CLM-2026-00000${number}`,
    state: "awaiting_review",
    policyholderName: `Holder ${number}`,
    ...claim,
  };
}

// Newest first, as the list shows them. The second one has nothing to review.
const CLAIMS: readonly FakeClaim[] = [
  awaiting(4),
  awaiting(3, { state: "reviewed" }),
  awaiting(2),
  awaiting(1),
];

function render(url: string, claims = CLAIMS, api: Partial<ClaimsApi> = {}) {
  return renderClaims({ ...createFakeClaimsApi({ claims }), ...api }, { url });
}

function click(name: string | RegExp): void {
  fireEvent.click(screen.getByRole("button", { name }));
}

function press(key: string, options: KeyboardEventInit = {}): void {
  fireEvent.keyDown(document.activeElement ?? document.body, { key, ...options });
}

async function seeClaim(number: number): Promise<HTMLElement> {
  const heading = await screen.findByRole("heading", { name: `CLM-2026-00000${number}` });
  // Whoever can't see the page change is told by the focus.
  await waitFor(() => {
    expect(document.activeElement).toBe(heading);
  });
  return heading;
}

async function seeList(): Promise<void> {
  await screen.findByRole("heading", { name: "My Claims" });
}

// Decides all 21 fields of the fake's made-up document, and submits them.
async function review(): Promise<void> {
  await screen.findByRole("button", { name: "Submit review" });
  click("Accept 18 unflagged");
  click("Accept Phone");
  click("Accept Email");
  const amount = screen.getByRole("textbox", { name: "Contents: amount claimed" });
  fireEvent.change(amount, { target: { value: "$12,480.00" } });
  click("Submit review");
}

test("the pager walks through the Claims that await a Review, and round again", async () => {
  render("/?open=claim-4");
  await seeClaim(4);
  expect(await screen.findByText("1 of 3 awaiting review")).toBeDefined();

  click(/^Next Claim/u);
  await seeClaim(2);
  expect(screen.getByText("2 of 3 awaiting review")).toBeDefined();
  click(/^Next Claim/u);
  await seeClaim(1);
  click(/^Next Claim/u);
  await seeClaim(4);
  click(/^Previous Claim/u);
  await seeClaim(1);
});

test("a Claim that needs no Review still leads to those that do", async () => {
  render("/?open=claim-3");
  await seeClaim(3);

  expect(await screen.findByText("3 awaiting review")).toBeDefined();
  click(/^Next Claim/u);

  await seeClaim(2);
});

test("j, k and Escape move between the Claims and the list", async () => {
  render("/");
  await screen.findByRole("row", { name: /CLM-2026-000004/u });

  press("j");
  await seeClaim(4);
  press("j");
  await seeClaim(2);
  press("k");
  await seeClaim(4);
  press("Escape");
  await seeList();

  // Back where they were, not at the top of the page.
  await waitFor(() => {
    expect(document.activeElement?.textContent).toBe("CLM-2026-000004");
  });
});

// "j" is also a letter, and Ctrl+J a command of the browser.
test("typing and other shortcuts don't leave the Claim", async () => {
  const router = render("/?open=claim-4");
  await screen.findByText("1 of 3 awaiting review");
  const email = screen.getByRole("textbox", { name: "Email" });

  email.focus();
  press("j");
  press("Escape");
  email.blur();
  press("j", { ctrlKey: true });
  press("j", { metaKey: true });

  await Bun.sleep(20);
  expect(router.state.location.search).toEqual({ open: claimId("claim-4") });
});

// Whoever speaks to the computer, or hits a key by accident, sets off single letters
// without wanting to (WCAG 2.1.4). Escape is no letter, so it goes on working.
test("j and k can be turned off, and this browser remembers it", async () => {
  render("/?open=claim-4");
  await screen.findByText("1 of 3 awaiting review");

  click("Turn off keys j and k");
  press("j");
  press("k");
  await Bun.sleep(20);
  await seeClaim(4);
  expect(screen.getByRole("button", { name: "Next Claim" })).toBeDefined();
  press("Escape");
  await seeList();

  cleanup();
  const router = render("/?open=claim-4");
  await screen.findByText("1 of 3 awaiting review");
  press("j");
  await Bun.sleep(20);
  expect(router.state.location.search).toEqual({ open: claimId("claim-4") });

  click("Turn on keys j and k");
  press("j");
  await seeClaim(2);
});

test("a stored setting that nobody wrote leaves the keys on", async () => {
  localStorage.setItem("claims:review-keys", "{broken");
  render("/?open=claim-4");
  await screen.findByText("1 of 3 awaiting review");

  press("j");

  await seeClaim(2);
});

test("the keys do nothing behind a dialog", async () => {
  const router = render("/");
  await screen.findByRole("row", { name: /CLM-2026-000004/u });

  click("New Claim");
  const dialog = await screen.findByRole("dialog", { name: "New Claim" });
  fireEvent.keyDown(within(dialog).getByRole("button", { name: "Open Claim" }), { key: "j" });

  await Bun.sleep(20);
  expect(router.state.location.search).toEqual({});
});

test("a submitted Review leads to the next Claim, and a message to the finished one", async () => {
  render("/?open=claim-2");
  await screen.findByText("2 of 3 awaiting review");

  await review();

  await seeClaim(1);
  expect(screen.getByText("2 of 2 awaiting review")).toBeDefined();
  const message = "CLM-2026-000002 is now Reviewed. This is the next Claim.";
  expect(screen.getByText(message)).toBeDefined();
  fireEvent.click(screen.getByRole("link", { name: "View CLM-2026-000002" }));
  await seeClaim(2);
  expect(screen.getByText("Reviewed", { exact: true })).toBeDefined();
  expect(screen.queryByText(message)).toBeNull();
});

test("the last Review leads to the list, which points out the finished Claim", async () => {
  render("/?open=claim-1", [awaiting(3, { state: "reviewed" }), awaiting(1)]);

  await review();

  await seeList();
  const row = await screen.findByRole("row", { name: /CLM-2026-000001/u });
  expect(within(row).getByText("Reviewed")).toBeDefined();
  expect(within(row).getByText("Just now, by you")).toBeDefined();
  await waitFor(() => {
    expect(document.activeElement).toBe(within(row).getByRole("link"));
  });
  expect(screen.getByText(/No other Claim here awaits a Review/u)).toBeDefined();
  click("Dismiss");
  expect(screen.queryByText(/No other Claim here awaits a Review/u)).toBeNull();
  expect(within(row).getByText("Just now, by you")).toBeDefined();
});

// The server hears of a Review once it is complete, so leaving must not lose it.
test("a Review that was begun is still there after other Claims", async () => {
  render("/?open=claim-4");
  await screen.findByText("1 of 3 awaiting review");
  click("Accept Phone");
  fireEvent.change(screen.getByRole("textbox", { name: "Email" }), {
    target: { value: "m.vance@example.com" },
  });

  click(/^Next Claim/u);
  await seeClaim(2);
  expect(await screen.findByText(/^0 of 21 reviewed/u)).toBeDefined();
  fireEvent.click(screen.getByRole("link", { name: "My Claims" }));

  await seeList();
  const row = screen.getByRole("row", { name: /CLM-2026-000004/u });
  expect(within(row).getByText("In progress 2/21")).toBeDefined();
  fireEvent.click(within(row).getByRole("link"));
  await seeClaim(4);
  expect(screen.getByText(/^2 of 21 reviewed/u)).toBeDefined();
  expect(screen.getByRole("textbox", { name: "Email" })).toHaveProperty(
    "value",
    "m.vance@example.com",
  );
});

function wouldAsk(): boolean {
  return !globalThis.dispatchEvent(new Event("beforeunload", { cancelable: true }));
}

test("closing the tab asks first while a Review is unsubmitted", async () => {
  render("/?open=claim-1", [awaiting(1)]);
  await screen.findByRole("button", { name: "Submit review" });
  expect(wouldAsk()).toBe(false);

  click("Accept Phone");
  expect(wouldAsk()).toBe(true);

  click("Undo Phone");
  expect(wouldAsk()).toBe(false);
  await review();
  await seeList();
  expect(wouldAsk()).toBe(false);
});

// The list was loaded while the Claim's document was still being read.
test("a Claim joins the queue as soon as its fields arrive", async () => {
  const fake = createFakeClaimsApi({ claims: [awaiting(1)], readMs: 50 });
  const { claim, grant } = await fake.openClaimByUpload("key-1");
  await fake.uploadDocument(grant, new File(["%PDF-"], "claim.pdf"), () => {});

  renderClaims(fake, { url: `/?open=${claim.id}` });

  // Two reads in a row, which can take longer than the default second on a busy machine.
  const patient = { timeout: 3000 };
  expect(await screen.findByText("1 awaiting review", {}, patient)).toBeDefined();
  expect(await screen.findByText("1 of 2 awaiting review", {}, patient)).toBeDefined();
});
