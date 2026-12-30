// PROTOTYPE (throwaway) for "Prototype: the damaged-items table and the recommendation
// panel" (#161). Three variants of settling a Reviewed Claim, on the existing Claim page,
// switchable via ?variant=A|B|C; ?scenario= picks the state to look at.
import { useNavigate, useSearch } from "@tanstack/react-router";

import { PrototypeSwitcher } from "@/shared/prototype-switcher";

import { type Scenario, SCENARIOS, useSettlementSim } from "./use-settlement-sim";
import { NAME as A_NAME, VariantA } from "./variant-a-sheet";
import { NAME as B_NAME, VariantB } from "./variant-b-report";
import { NAME as C_NAME, VariantC } from "./variant-c-items";

const VARIANTS = [
  { key: "A", name: A_NAME },
  { key: "B", name: B_NAME },
  { key: "C", name: C_NAME },
];

export function PrototypeSettlement() {
  const search: { variant?: string; scenario?: string } = useSearch({ strict: false });
  const navigate = useNavigate();
  const variant = search.variant ?? "A";
  const scenario = (
    search.scenario !== undefined && search.scenario in SCENARIOS ? search.scenario : "recommended"
  ) as Scenario;
  const set = (patch: { variant?: string; scenario?: string }) =>
    void navigate({ to: "/", search: { ...search, ...patch }, replace: true });
  return (
    <>
      <Flow key={`${variant}-${scenario}`} variant={variant} scenario={scenario} />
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
      </PrototypeSwitcher>
    </>
  );
}

function Flow({ variant, scenario }: { variant: string; scenario: Scenario }) {
  const sim = useSettlementSim(scenario);
  return (
    <>
      {variant === "A" && <VariantA sim={sim} />}
      {variant === "B" && <VariantB sim={sim} />}
      {variant === "C" && <VariantC sim={sim} />}
    </>
  );
}
