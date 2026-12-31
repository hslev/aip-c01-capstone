import { type ReactNode, useId } from "react";

import { Label } from "@/shared/ui/label";

import type { ClaimDetail } from "../hooks/use-claim";
import {
  type FactName,
  GAP_FACTS,
  type GapFact,
  parseFact,
  type SettlementView,
} from "../hooks/use-settlement";
import { FIELD_CHOICES } from "./field-choices";
import { displayValue, Missing } from "./field-value";
import { FACT_HELP, FACT_NAMES, money } from "./settlement-text";
import { SheetInput, SheetSelect, useHelp } from "./sheet-field";

const BELOW_FLOOR_NAMES = { yes: "Yes", no: "No", unknown: "Unknown" } as const;
// The most the National Flood Insurance Program insures a house for. One insured for that
// much counts as fully insured, whatever it costs.
const MAXIMUM_COVERAGE_CENTS = 25_000_000;

type FactProps = { settlement: SettlementView; fact: FactName; label: ReactNode };

const CHOICES: { readonly [fact in FactName]?: Readonly<Record<string, string>> | undefined } = {
  below_floor_limits: BELOW_FLOOR_NAMES,
  building_type: FIELD_CHOICES.building_type,
  occupancy: FIELD_CHOICES.occupancy,
};

function textOf(value: string | number | null): string {
  return typeof value === "number" ? money(value) : (value ?? "");
}

function FactControl({ settlement, fact, id }: Omit<FactProps, "label"> & { id: string }) {
  const { contents, saving, changeFact } = settlement;
  const value = textOf(contents?.facts[fact] ?? null);
  const isRefused = saving.refused.includes(`/facts/${fact}`);
  const { control, message } = useHelp(FACT_HELP[fact], isRefused);
  const names = CHOICES[fact];
  const change = (typed: string): boolean => {
    const parsed = parseFact(fact, typed);
    if (parsed.ok) {
      changeFact(fact, parsed.value);
    }
    return parsed.ok;
  };
  if (names === undefined) {
    return (
      <SheetInput
        id={id}
        inputMode="decimal"
        placeholder="$"
        className="w-40"
        value={value}
        onFinish={change}
        help={FACT_HELP[fact]}
        isRefused={isRefused}
      />
    );
  }
  return (
    <>
      <SheetSelect
        id={id}
        names={names}
        {...(fact === "below_floor_limits" ? {} : { blank: "Choose…" })}
        value={value}
        onChange={(event) => {
          change(event.currentTarget.value);
        }}
        {...control}
      />
      {message}
    </>
  );
}

function Fact({ settlement, fact, label }: FactProps) {
  const id = useId();
  const value = settlement.contents?.facts[fact] ?? null;
  if (settlement.isLocked) {
    const said = textOf(value);
    return (
      <Known name={label}>
        {value === null ? <Missing>Blank</Missing> : (CHOICES[fact]?.[said] ?? said)}
      </Known>
    );
  }
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id} className="leading-snug">
        {label}
      </Label>
      <FactControl settlement={settlement} fact={fact} id={id} />
    </div>
  );
}

function Known({ name, children }: { name: ReactNode; children: ReactNode }) {
  return (
    <dl className="flex flex-col gap-0.5">
      <dt className="text-muted-foreground">{name}</dt>
      <dd>{children}</dd>
    </dl>
  );
}

type Gap = (typeof GAP_FACTS)[number];

function reviewedValue({ reviewed }: ClaimDetail, [, field]: Gap): string | null {
  return reviewed.find((value) => value.field === field)?.value ?? null;
}

// The Review has amounts as dollars with two decimals.
function centsOf(dollars: string): number {
  return Math.round(Number(dollars) * 100);
}

function ReviewedFact({ gap, value }: { gap: Gap; value: string }) {
  const [fact, field] = gap;
  return (
    <Known name={FACT_NAMES[fact]}>
      {CHOICES[fact] === undefined ? money(centsOf(value)) : displayValue(field, value)}
    </Known>
  );
}

function buildingLimit(claim: ClaimDetail, { contents }: SettlementView): number | null {
  const reviewed = claim.reviewed.find(({ field }) => field === "coverage_a.amount_of_coverage");
  return typeof reviewed?.value === "string"
    ? centsOf(reviewed.value)
    : (contents?.facts.coverage_a_limit_cents ?? null);
}

function FullCostLabel({ isNeeded }: { isNeeded: boolean }) {
  return (
    <span>
      Full replacement cost of the house
      {!isNeeded && (
        <span className="font-normal text-muted-foreground">
          {" "}
          (not needed at the maximum coverage)
        </span>
      )}
    </span>
  );
}

function gapLabel(fact: GapFact): string {
  return `${FACT_NAMES[fact]} (blank in the Review)`;
}

// What the payout depends on besides the items. The Review stays as it was submitted: what
// it says is shown, and only what it left blank can be filled in here.
export function SettlementFacts({
  claim,
  settlement,
}: {
  claim: ClaimDetail;
  settlement: SettlementView;
}) {
  const headingId = useId();
  const facts = GAP_FACTS.map((gap) => ({ gap, value: reviewedValue(claim, gap) }));
  const isFullyInsured = (buildingLimit(claim, settlement) ?? 0) >= MAXIMUM_COVERAGE_CENTS;
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-4 rounded-md border p-4">
      <h2 id={headingId} className="font-semibold">
        Settlement Facts
      </h2>
      <div className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
        <Fact
          settlement={settlement}
          fact="full_replacement_cost_cents"
          label={<FullCostLabel isNeeded={!isFullyInsured} />}
        />
        <Fact
          settlement={settlement}
          fact="below_floor_limits"
          label="Elevated, with below-floor limits"
        />
        {facts.map(
          ({ gap, value }) =>
            value === null && (
              <Fact key={gap[0]} settlement={settlement} fact={gap[0]} label={gapLabel(gap[0])} />
            ),
        )}
      </div>
      {facts.some(({ value }) => value !== null) && (
        <div className="flex flex-wrap gap-x-8 gap-y-2 border-t pt-3 text-sm">
          {facts.map(
            ({ gap, value }) =>
              value !== null && <ReviewedFact key={gap[0]} gap={gap} value={value} />,
          )}
        </div>
      )}
    </section>
  );
}
