// PROTOTYPE (throwaway) for "Prototype: the damaged-items table and the recommendation
// panel" (#161). Three variants of settling a Reviewed Claim, on the existing Claim page,
// switchable via ?variant=A|B|C; ?scenario= picks the state to look at.
import { useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect, useState } from "react";

import { PrototypeSwitcher } from "@/shared/prototype-switcher";
import { Tabs, TabsContent } from "@/shared/ui/tabs";

import type { ClaimDetail, FieldKey } from "../../hooks/use-claim";
import { LifecycleTabs, stepsOfReviewed } from "./lifecycle";
import { ADD_WAYS, type AddWay } from "./add-item";
import { ShowFieldContext } from "./parts";
import { DocumentPages, ReviewedFieldsView } from "./reviewed-fields-view";
import { type Scenario, SCENARIOS, type Sim, useSettlementSim } from "./use-settlement-sim";
import { NAME as A_NAME, VariantA } from "./variant-a-sheet";
import { NAME as B_NAME, VariantB } from "./variant-b-report";
import { NAME as C_NAME, VariantC } from "./variant-c-items";

const VARIANTS = [
  { key: "A", name: A_NAME },
  { key: "B", name: B_NAME },
  { key: "C", name: C_NAME },
];

export function PrototypeSettlement({ claim }: { claim: ClaimDetail }) {
  const search: { variant?: string; scenario?: string; view?: string; add?: string } = useSearch({
    strict: false,
  });
  const navigate = useNavigate();
  const variant = search.variant ?? "A";
  const scenario = (
    search.scenario !== undefined && search.scenario in SCENARIOS ? search.scenario : "recommended"
  ) as Scenario;
  const way = (search.add !== undefined && search.add in ADD_WAYS ? search.add : "row") as AddWay;
  const set = (patch: Partial<typeof search>, replace = true) =>
    void navigate({ to: "/", search: { ...search, ...patch }, replace });
  return (
    <>
      <Flow
        key={`${variant}-${scenario}-${way}`}
        claim={inScenario(claim, scenario)}
        variant={variant}
        scenario={scenario}
        way={way}
        view={search.view === "fields" || search.view === "document" ? search.view : "settlement"}
        onView={(view, replace) => {
          set({ view }, replace);
        }}
      />
      <PrototypeSwitcher
        variants={VARIANTS}
        current={variant}
        onChange={(v) => {
          set({ variant: v });
        }}
      >
        <select
          aria-label="Scenario"
          className="rounded bg-neutral-800 px-1 py-0.5"
          value={scenario}
          onChange={(e) => {
            set({ scenario: e.target.value });
          }}
        >
          {Object.entries(SCENARIOS).map(([key, name]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
        {variant === "A" && (
          <select
            aria-label="Adding items"
            className="rounded bg-neutral-800 px-1 py-0.5"
            value={way}
            onChange={(e) => {
              set({ add: e.target.value });
            }}
          >
            {Object.entries(ADD_WAYS).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        )}
      </PrototypeSwitcher>
    </>
  );
}

// What the scenario says the Review decided, as corrections of the sample Claim.
const REVIEWED_IN: { [scenario in Scenario]?: { [field in FieldKey]?: string | null } } = {
  gaps: { "coverage_a.amount_of_coverage": "200000.00", "coverage_b.deductible": null },
  uninsured: { building_type: "multi_family" },
  warnings: {
    building_type: "condominium",
    "coverage_a.amount_of_coverage": "180000.00",
    signature_present: "false",
    date_signed: "2026-12-11",
    cause_of_loss: "loss_avoidance_only",
  },
};

function inScenario(claim: ClaimDetail, scenario: Scenario): ClaimDetail {
  const changes = REVIEWED_IN[scenario] ?? {};
  return {
    ...claim,
    reviewed: claim.reviewed.map((f) => {
      const value = changes[f.field];
      return value === undefined ? f : { ...f, value, decision: "correct" };
    }),
  };
}

type View = "document" | "fields" | "settlement";

function Flow({
  claim,
  variant,
  scenario,
  way,
  view,
  onView,
}: {
  claim: ClaimDetail;
  variant: string;
  scenario: Scenario;
  way: AddWay;
  view: View;
  onView: (view: View, replace: boolean) => void;
}) {
  const sim = useSettlementSim(scenario);
  // Whatever takes the focus stays clear of the bar at the bottom and the table's headings.
  useEffect(() => {
    const page = document.documentElement.style;
    page.scrollPaddingBottom = "14rem";
    page.scrollPaddingTop = "3.5rem";
    return () => {
      page.scrollPaddingBottom = "";
      page.scrollPaddingTop = "";
    };
  }, []);
  const [selected, setSelected] = useState<FieldKey | null>(null);
  const [jumps, setJumps] = useState(0);
  // B splits the settlement in two, which sit beside the fields: no tabs within tabs.
  const hasReport = sim.settlement !== null || sim.run !== null || sim.failure !== null;
  const [step, setStep] = useState<"items" | "report">(hasReport ? "report" : "items");
  const [hadReport, setHadReport] = useState(hasReport);
  // Asking moves on to the report, where the wait is shown.
  if (hasReport !== hadReport) {
    setHadReport(hasReport);
    if (hasReport) setStep("report");
  }
  const settlementTab = variant === "B" ? step : "settlement";
  return (
    <ShowFieldContext
      value={(field) => {
        setSelected(field);
        setJumps(jumps + 1);
        // A step of its own in the history: Back returns to the settlement.
        onView("fields", false);
      }}
    >
      <Tabs
        value={view === "settlement" ? settlementTab : view}
        onValueChange={(tab) => {
          if (tab === "items" || tab === "report") setStep(tab);
          onView(tab === "fields" || tab === "document" ? tab : "settlement", true);
        }}
        className="gap-5"
      >
        <LifecycleTabs steps={stepsOfReviewed(claim, variant, sim)} />
        <TabsContent value="document">
          <DocumentPages
            claim={claim}
            onPick={(field) => {
              setSelected(field);
              setJumps(jumps + 1);
              onView("fields", false);
            }}
          />
        </TabsContent>
        {/* Both stay in place, so that a half-typed item is still there on the way back. */}
        <TabsContent value="fields" forceMount className="data-[state=inactive]:hidden">
          <ReviewedFieldsView
            claim={claim}
            selected={selected}
            onSelect={setSelected}
            jumps={jumps}
            isShown={view === "fields"}
          />
        </TabsContent>
        {variant === "B" ? (
          <VariantB
            sim={sim}
            onItems={() => {
              setStep("items");
            }}
          />
        ) : (
          <TabsContent value="settlement" forceMount className="data-[state=inactive]:hidden">
            {variant === "C" ? <VariantC sim={sim} /> : <VariantA sim={sim} way={way} />}
          </TabsContent>
        )}
      </Tabs>
    </ShowFieldContext>
  );
}
