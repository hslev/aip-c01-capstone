// PROTOTYPE (throwaway): what the Review settled, to look things up and check them against
// the document. Values stand in groups by meaning; only what isn't plain is marked.
import { cn } from "cn";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";

import type { ClaimDetail, FieldKey } from "../../hooks/use-claim";
import {
  cropAround,
  fullPage,
  type PageArea,
  type Pdf,
  useClaimDocument,
} from "../../hooks/use-claim-document";
import { FIELD_NAMES } from "../field-names";
import { AsWritten, displayValue, Missing } from "../field-value";
import { money } from "./model";

const DAY = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });
const COVERAGE_ROWS = [
  ["Coverage limit", "amount_of_coverage"],
  ["Deductible", "deductible"],
  ["Claimed", "amount_claimed"],
] as const;

function shown(field: FieldKey, value: string): string {
  if (field.startsWith("coverage_") || field === "net_amount_claimed") return money(Number(value));
  if (field.startsWith("date_")) return DAY.format(new Date(value));
  if (field === "property_state") return value;
  return displayValue(field, value);
}

function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);
}

type Lookup = {
  value: (field: FieldKey) => string | null;
  isCorrected: (field: FieldKey) => boolean;
  written: (field: FieldKey) => string | null;
  boxes: (fields: readonly FieldKey[]) => readonly PageArea[];
  wasRead: boolean;
  selected: FieldKey | null;
  onSelect: (field: FieldKey) => void;
};

function Corrections({ fields, look }: { fields: readonly FieldKey[]; look: Lookup }) {
  return fields.filter(look.isCorrected).map((field) => (
    <span key={field} className="block text-xs text-amber-700 dark:text-amber-400">
      Corrected{fields.length > 1 && ` (${FIELD_NAMES[field].toLowerCase()})`}. Document:{" "}
      <AsWritten field={field} written={look.written(field)} wasRead={look.wasRead} />
    </span>
  ));
}

const PICK =
  "w-full rounded-md px-2 py-1.5 text-left outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring aria-pressed:bg-amber-100 dark:aria-pressed:bg-amber-950";

// One line of a group. It may join fields that are read together, such as an address.
function Fact({
  name,
  fields,
  text,
  look,
}: {
  name: string;
  fields: readonly [FieldKey, ...FieldKey[]];
  text?: string | null;
  look: Lookup;
}) {
  const [first] = fields;
  const value = look.value(first);
  const content = text === undefined ? value !== null && shown(first, value) : text;
  return (
    <button
      type="button"
      data-field={first}
      aria-pressed={look.selected !== null && fields.includes(look.selected)}
      className={cn(PICK, "grid grid-cols-[8rem_1fr] gap-x-3")}
      onClick={() => {
        look.onSelect(first);
      }}
    >
      <span className="text-muted-foreground">{name}</span>
      <span className="wrap-anywhere">
        {content === false || content === null ? <Missing>Blank</Missing> : content}
        <Corrections fields={fields} look={look} />
      </span>
    </button>
  );
}

function Amount({ field, look, name }: { field: FieldKey; look: Lookup; name: string }) {
  const value = look.value(field);
  return (
    <button
      type="button"
      data-field={field}
      aria-label={`${name}: ${value === null ? "blank" : shown(field, value)}`}
      aria-pressed={look.selected === field}
      className={cn(PICK, "text-right tabular-nums")}
      onClick={() => {
        look.onSelect(field);
      }}
    >
      {value === null ? <Missing>Blank</Missing> : shown(field, value)}
      <Corrections fields={[field]} look={look} />
    </button>
  );
}

function Amounts({ look }: { look: Lookup }) {
  return (
    <table className="w-full table-fixed">
      <thead className="text-muted-foreground">
        <tr>
          <td className="w-34" />
          <th scope="col" className="px-2 py-1 text-right font-normal">
            Building
          </th>
          <th scope="col" className="px-2 py-1 text-right font-normal">
            Contents
          </th>
        </tr>
      </thead>
      <tbody>
        {COVERAGE_ROWS.map(([name, key]) => (
          <tr key={key} className="align-top">
            <th scope="row" className="px-2 py-1.5 text-left font-normal text-muted-foreground">
              {name}
            </th>
            <td>
              <Amount field={`coverage_a.${key}`} name={`Building, ${name}`} look={look} />
            </td>
            <td>
              <Amount field={`coverage_b.${key}`} name={`Contents, ${name}`} look={look} />
            </td>
          </tr>
        ))}
        <tr className="border-t align-top font-medium">
          <th scope="row" colSpan={2} className="px-2 py-1.5 text-left font-medium">
            Net amount claimed
          </th>
          <td>
            <Amount field="net_amount_claimed" name="Net amount claimed" look={look} />
          </td>
        </tr>
      </tbody>
    </table>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border p-3">
      <h2 className="mb-1 px-2 font-semibold">{title}</h2>
      {children}
    </section>
  );
}

const NO_MARKS: readonly PageArea[] = [];

function Canvas({
  pdf,
  area,
  label,
  marks = NO_MARKS,
}: {
  pdf: Pdf;
  area: PageArea;
  label: string;
  marks?: readonly PageArea[];
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const leaving = new AbortController();
    if (ref.current !== null) {
      pdf.draw(ref.current, area, { marks, signal: leaving.signal }).catch(() => undefined);
    }
    return () => {
      leaving.abort();
    };
  }, [pdf, area, marks]);
  return <canvas ref={ref} role="img" aria-label={label} className="block w-full bg-white" />;
}

// Its place in the document, close up.
function CloseUp({
  pdf,
  boxes: initial,
  name,
}: {
  pdf: Pdf;
  boxes: readonly PageArea[];
  name: string;
}) {
  const [boxes] = useState(initial);
  const [area] = useState(() => {
    const [first, ...others] = boxes;
    return first === undefined ? null : cropAround([first, ...others]);
  });
  return area === null ? (
    <p className="text-sm text-muted-foreground">Not found on the document.</p>
  ) : (
    <div className="overflow-hidden rounded-md border">
      <Canvas pdf={pdf} area={area} marks={boxes} label={`${name}, close up`} />
    </div>
  );
}

function Page({
  pdf,
  page,
  claim,
  onSelect,
  group,
}: {
  pdf: Pdf;
  page: number;
  claim: ClaimDetail;
  onSelect: (field: FieldKey) => void;
  group: readonly FieldKey[];
}) {
  const [area] = useState(() => fullPage(page));
  return (
    <div className="relative overflow-hidden rounded-md border">
      <Canvas pdf={pdf} area={area} label={`Proof of Loss, page ${page}`} />
      {/* For the mouse only: the list has the same fields for the keyboard. */}
      {claim.fields.flatMap(({ field, origin, boxes }) =>
        origin === "extraction"
          ? boxes
              .filter((box) => box.page === page)
              .map((box) => (
                <button
                  key={`${field}-${box.top}-${box.left}`}
                  type="button"
                  tabIndex={-1}
                  aria-hidden
                  title={FIELD_NAMES[field]}
                  className={cn(
                    "absolute cursor-pointer rounded-xs hover:bg-amber-500/20",
                    group.includes(field) && "bg-amber-400/25 ring-2 ring-amber-600",
                  )}
                  style={{
                    left: `${box.left * 100}%`,
                    top: `${box.top * 100}%`,
                    width: `${box.width * 100}%`,
                    height: `${box.height * 100}%`,
                  }}
                  onClick={() => {
                    onSelect(field);
                  }}
                />
              ))
          : [],
      )}
    </div>
  );
}

const ADDRESS = ["property_street", "property_city", "property_state", "property_zip"] as const;
const SIGNED = ["signature_present", "date_signed"] as const;

// The fields read together with this one.
function groupOf(field: FieldKey | null): readonly FieldKey[] {
  if (field === null) return [];
  return [ADDRESS, SIGNED].find((group: readonly FieldKey[]) => group.includes(field)) ?? [field];
}

function DocumentPanel({ claim, look }: { claim: ClaimDetail; look: Lookup }) {
  const { document: pdf, hasFailed } = useClaimDocument(claim);
  const group = groupOf(look.selected);
  const boxes = look.boxes(group);
  const [turned, setTurned] = useState({ for: look.selected, page: boxes[0]?.page ?? 1 });
  // Another field turns to its own page.
  if (turned.for !== look.selected) {
    setTurned({ for: look.selected, page: boxes[0]?.page ?? turned.page });
  }
  const name = look.selected === null ? null : FIELD_NAMES[look.selected];
  return (
    <aside
      aria-label="Proof of Loss"
      className="flex flex-col gap-3 self-start rounded-lg border bg-background p-3 max-lg:sticky max-lg:top-0 max-lg:z-10 max-lg:order-first lg:sticky lg:top-4"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">Proof of Loss</h2>
        {pdf !== undefined && pdf.pageCount > 1 && (
          <div className="flex items-center gap-2 text-xs">
            {[-1, 1].map((step) => (
              <Button
                key={step}
                size="xs"
                variant="outline"
                disabled={turned.page + step < 1 || turned.page + step > pdf.pageCount}
                onClick={() => {
                  setTurned({ ...turned, page: turned.page + step });
                }}
              >
                {step < 0 ? "Previous" : "Next"}
              </Button>
            ))}
            Page {turned.page} of {pdf.pageCount}
          </div>
        )}
      </div>
      {hasFailed && <p>The document can't be shown.</p>}
      {name === null ? (
        <p className="text-muted-foreground">Pick a field to see where it stands.</p>
      ) : (
        pdf !== undefined && <CloseUp key={look.selected} pdf={pdf} boxes={boxes} name={name} />
      )}
      {pdf !== undefined && (
        <div className="max-lg:hidden">
          <Page
            key={turned.page}
            pdf={pdf}
            page={turned.page}
            claim={claim}
            onSelect={look.onSelect}
            group={group}
          />
        </div>
      )}
    </aside>
  );
}

const NO_FIELDS: readonly FieldKey[] = [];

// The document itself, large enough to read. A value leads to what the Review made of it.
export function DocumentPages({
  claim,
  onPick,
}: {
  claim: ClaimDetail;
  onPick: (field: FieldKey) => void;
}) {
  const { document: pdf, hasFailed } = useClaimDocument(claim);
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-3 pb-20 text-sm">
      <p className="text-muted-foreground">
        {hasFailed
          ? "The document can't be shown."
          : "As it was sent. Click a value to see what the Review made of it."}
      </p>
      {pdf !== undefined &&
        Array.from({ length: pdf.pageCount }, (_, i) => (
          <Page key={i} pdf={pdf} page={i + 1} claim={claim} onSelect={onPick} group={NO_FIELDS} />
        ))}
    </div>
  );
}

export function ReviewedFieldsView({
  claim,
  selected,
  onSelect,
  jumps,
  isShown,
}: {
  claim: ClaimDetail;
  selected: FieldKey | null;
  onSelect: (field: FieldKey) => void;
  // Goes up when another view sends the Adjuster here for `selected`.
  jumps: number;
  isShown: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const arrived = useRef(0);
  // The address changes a moment after the jump, and a hidden button takes no focus.
  useEffect(() => {
    if (isShown && jumps > arrived.current) {
      arrived.current = jumps;
      ref.current?.querySelector<HTMLElement>('[aria-pressed="true"]')?.focus();
    }
  }, [jumps, isShown]);

  const wasRead = claim.extractionFailure === null;
  const read = (field: FieldKey) =>
    claim.fields.find((f) => f.field === field && f.origin === "extraction");
  const reviewed = (field: FieldKey) => claim.reviewed.find((f) => f.field === field);
  const look: Lookup = {
    value: (field) => reviewed(field)?.value ?? null,
    // Of a document that couldn't be read, every value was typed: nothing to compare with.
    isCorrected: (field) => wasRead && reviewed(field)?.decision === "correct",
    written: (field) => read(field)?.raw ?? null,
    boxes: (fields) => fields.flatMap((field) => read(field)?.boxes ?? []),
    wasRead,
    selected,
    onSelect,
  };
  const corrected = claim.reviewed.filter((f) => wasRead && f.decision === "correct");
  const blank = claim.reviewed.filter((f) => f.value === null);

  const parts = ADDRESS.map(look.value);
  const [street, city, state, zip] = parts;
  const stateAndZip = [state, zip].filter((part) => part !== null).join(" ");
  const address = [street, city, stateAndZip === "" ? null : stateAndZip]
    .filter((part) => part !== null)
    .join(", ");
  const loss = look.value("date_of_loss");
  const signedOn = look.value("date_signed");
  const signature = look.value("signature_present");
  const signedDate =
    signedOn === null
      ? "date blank"
      : `${shown("date_signed", signedOn)}${loss === null ? "" : `, ${daysBetween(loss, signedOn)} days after the loss`}`;
  const signed =
    signature === null ? null : signature === "true" ? signedDate : `Not signed (${signedDate})`;

  const exceptions = (name: string, fields: typeof corrected) =>
    fields.length > 0 && (
      <span>
        {fields.length} {name}:{" "}
        {fields.map(({ field }, i) => (
          <span key={field}>
            {i > 0 && ", "}
            <button
              type="button"
              className="text-foreground underline underline-offset-4"
              onClick={() => {
                onSelect(field);
              }}
            >
              {FIELD_NAMES[field]}
            </button>
          </span>
        ))}
      </span>
    );

  return (
    <div ref={ref} className="flex flex-col gap-4 pb-20 text-sm">
      <p className="flex flex-wrap gap-x-5 gap-y-1 text-muted-foreground">
        <span>
          {wasRead
            ? `${claim.reviewed.length} fields reviewed`
            : "Entered by hand, because the document couldn't be read"}
        </span>
        {exceptions("corrected", corrected)}
        {exceptions("blank", blank)}
      </p>
      <div className={cn("grid gap-4", claim.hasDocument && "lg:grid-cols-[1fr_27rem]")}>
        <div className="flex flex-col gap-4">
          <Group title="Amounts">
            <Amounts look={look} />
          </Group>
          <Group title="Loss">
            <Fact name="Date of loss" fields={["date_of_loss"]} look={look} />
            <Fact name="Cause" fields={["cause_of_loss"]} look={look} />
            <Fact name="Signed" fields={SIGNED} text={signed} look={look} />
          </Group>
          <Group title="Property">
            <Fact
              name="Address"
              fields={ADDRESS}
              text={address === "" ? null : address}
              look={look}
            />
            <Fact name="Building type" fields={["building_type"]} look={look} />
            <Fact name="Occupancy" fields={["occupancy"]} look={look} />
          </Group>
          <Group title="Policyholder">
            <Fact name="Name" fields={["policyholder_name"]} look={look} />
            <Fact name="Policy number" fields={["policy_number"]} look={look} />
            <Fact name="Phone" fields={["phone"]} look={look} />
            <Fact name="Email" fields={["email"]} look={look} />
          </Group>
        </div>
        {claim.hasDocument && <DocumentPanel claim={claim} look={look} />}
      </div>
    </div>
  );
}
