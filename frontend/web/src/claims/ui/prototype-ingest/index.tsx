// PROTOTYPE (throwaway) for "Prototype: upload and review screens" (#101):
// three variants of the Adjuster's open → extract → review → submit flow, on the
// existing Claims route, switchable via ?variant=A|B|C. Also ?scenario=
// clean|duplicate|failed, ?stage=start|review (jump straight to review) and
// ?threshold=0.7|0.8|0.9 (the low-confidence highlight, display only).
import { useNavigate, useSearch } from "@tanstack/react-router";

import { PrototypeSwitcher } from "@/shared/prototype-switcher";

import { SCENARIOS, type ScenarioKey } from "./fixtures";
import { type Stage, useIngestSim } from "./use-ingest-sim";
import { NAME as A_NAME, VariantA } from "./variant-a-split";
import { NAME as B_NAME, VariantB } from "./variant-b-guided";
import { type Shell, SHELL_NAMES, VariantCNav } from "./variant-c-nav";
import { NAME as C_NAME, VariantC } from "./variant-c-table";

// Round 2: C won; the switcher now cycles C's navigation shells. Round 1's
// A, B and C stay reachable via ?variant=A|B|C.
const VARIANTS = (["C1a", "C1b", "C1c", "C1"] as const).map((key) => ({
  key,
  name: SHELL_NAMES[key],
}));
const ROUND_1 = { A: A_NAME, B: B_NAME, C: C_NAME };

export type PrototypeSearch = {
  variant?: string;
  scenario?: ScenarioKey;
  stage?: Stage;
  threshold?: number;
  open?: string;
};

export function PrototypeIngest() {
  const search: PrototypeSearch = useSearch({ strict: false });
  const navigate = useNavigate();
  const variant = search.variant ?? "C1a";
  const scenario = search.scenario ?? "clean";
  const threshold = search.threshold ?? 0.8;
  const set = (patch: Partial<PrototypeSearch>) =>
    void navigate({ to: "/", search: { ...search, ...patch }, replace: true });

  return (
    <>
      <Flow
        key={`${variant}-${scenario}-${search.stage ?? ""}-${threshold}`}
        variant={variant}
        scenario={scenario}
        stage={search.stage}
        threshold={threshold}
      />
      <PrototypeSwitcher
        variants={
          variant in ROUND_1
            ? [
                ...VARIANTS,
                { key: variant, name: `round 1: ${ROUND_1[variant as keyof typeof ROUND_1]}` },
              ]
            : VARIANTS
        }
        current={variant}
        onChange={(v) => set({ variant: v })}
      >
        <select
          aria-label="Scenario"
          className="rounded bg-neutral-800 px-1 py-0.5"
          value={scenario}
          onChange={(e) => set({ scenario: e.target.value as ScenarioKey })}
        >
          {Object.values(SCENARIOS).map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
            </option>
          ))}
        </select>
        <select
          aria-label="Low-confidence threshold"
          className="rounded bg-neutral-800 px-1 py-0.5"
          value={threshold}
          onChange={(e) => set({ threshold: Number(e.target.value) })}
        >
          {[0.7, 0.8, 0.9].map((t) => (
            <option key={t} value={t}>
              flag &lt; {Math.round(t * 100)}%
            </option>
          ))}
        </select>
        <button type="button" className="underline" onClick={() => set({ stage: "review" })}>
          jump to review
        </button>
        <button type="button" className="underline" onClick={() => set({ stage: "start" })}>
          restart
        </button>
      </PrototypeSwitcher>
    </>
  );
}

function Flow({
  variant,
  scenario,
  stage,
  threshold,
}: {
  variant: string;
  scenario: ScenarioKey;
  stage: Stage | undefined;
  threshold: number;
}) {
  const sim = useIngestSim(scenario, stage, threshold);
  return (
    <>
      {variant === "A" && <VariantA sim={sim} />}
      {variant === "B" && <VariantB sim={sim} />}
      {variant === "C" && <VariantC sim={sim} />}
      {(["C1", "C1a", "C1b", "C1c", "C2", "C3"] as const).some((v) => v === variant) && (
        <VariantCNav sim={sim} shell={variant as Shell} threshold={threshold} />
      )}
      <pre className="mt-10 border-t pt-2 text-[10px] text-muted-foreground">
        state: {sim.stage} · opened via {sim.openedVia} · {sim.reviewed}/{sim.fields.length}{" "}
        reviewed · duplicate ack {String(sim.dupAck)} · warnings {sim.warnings.length}
      </pre>
    </>
  );
}
