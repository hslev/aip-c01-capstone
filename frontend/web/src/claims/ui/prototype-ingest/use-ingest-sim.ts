// PROTOTYPE (throwaway): an in-memory stand-in for the Claim Lifecycle (#96).
// No api, no Query: the question is how the screens look and behave.
import { useEffect, useState } from "react";

import { type Extraction, FIELDS, type FieldDef, SCENARIOS, type ScenarioKey } from "./fixtures";

export type Stage = "start" | "opened" | "uploading" | "extracting" | "review" | "reviewed";
export type Decision = {
  readonly status: "pending" | "accepted" | "corrected";
  readonly value: string;
};

export type FieldState = {
  readonly def: FieldDef;
  readonly extraction: Extraction | null;
  readonly formValue: string | null;
  readonly decision: Decision;
  readonly lowConfidence: boolean;
  readonly mismatch: boolean;
  readonly blankRequired: boolean;
  readonly needsAttention: boolean;
};

export type Sim = ReturnType<typeof useIngestSim>;

export function useIngestSim(
  scenarioKey: ScenarioKey,
  stageOverride: Stage | undefined,
  threshold: number,
) {
  const scenario = SCENARIOS[scenarioKey];
  const [stage, setStage] = useState<Stage>(stageOverride ?? "start");
  const [uploadPct, setUploadPct] = useState(stageOverride === undefined ? 0 : 100);
  const [openedVia, setOpenedVia] = useState(scenario.openedVia);
  const [decisions, setDecisions] = useState<Record<string, Decision>>(() =>
    initialDecisions(scenarioKey),
  );
  const [dupAck, setDupAck] = useState(false);
  const [submitErrors, setSubmitErrors] = useState<readonly string[]>([]);

  useEffect(() => {
    if (stage === "uploading") {
      const t = setInterval(() => setUploadPct((p) => Math.min(100, p + 9)), 120);
      return () => clearInterval(t);
    }
    if (stage === "extracting") {
      const t = setTimeout(() => setStage("review"), 3500);
      return () => clearTimeout(t);
    }
    return undefined;
  }, [stage]);

  useEffect(() => {
    if (stage === "uploading" && uploadPct >= 100) setStage("extracting");
  }, [stage, uploadPct]);

  const fields: FieldState[] = FIELDS.map((def) => {
    const extraction = scenario.extraction?.[def.key] ?? null;
    const formValue = scenario.formValues?.[def.key] ?? null;
    const decision = decisions[def.key] ?? { status: "pending", value: "" };
    const lowConfidence = extraction !== null && extraction.confidence < threshold;
    const mismatch = formValue !== null && extraction !== null && extraction.value !== formValue;
    const blankRequired = def.required !== null && decision.value === "";
    return {
      def,
      extraction,
      formValue,
      decision,
      lowConfidence,
      mismatch,
      blankRequired,
      needsAttention:
        lowConfidence ||
        mismatch ||
        blankRequired ||
        extraction === null ||
        extraction.value === "",
    };
  });

  const v = (key: string) => Number(decisions[key]?.value || Number.NaN);
  const warnings: string[] = [];
  const a = v("coverage_a.amount_claimed");
  const b = v("coverage_b.amount_claimed");
  const net = v("net_amount_claimed");
  if (!Number.isNaN(a) && !Number.isNaN(b) && !Number.isNaN(net) && Math.abs(a + b - net) > 0.005)
    warnings.push(`Net amount claimed (${fmt(net)}) ≠ A + B claimed (${fmt(a + b)}).`);
  for (const c of ["a", "b"] as const) {
    const claimed = v(`coverage_${c}.amount_claimed`);
    const cov = v(`coverage_${c}.amount_of_coverage`);
    if (claimed > cov)
      warnings.push(`Coverage ${c.toUpperCase()}: amount claimed exceeds the amount of coverage.`);
  }
  const signed = decisions["date_signed"]?.value ?? "";
  const lost = decisions["date_of_loss"]?.value ?? "";
  if (signed !== "" && lost !== "" && signed < lost)
    warnings.push("Date signed is before the date of loss.");

  const reviewed = fields.filter((f) => f.decision.status !== "pending").length;

  return {
    scenario,
    stage,
    uploadPct,
    openedVia,
    fields,
    warnings,
    reviewed,
    dupAck,
    submitErrors,
    setDupAck,
    openByForm: () => {
      // Form path: the Claim is Opened and waits for its Proof of Loss.
      setOpenedVia("form");
      setStage("opened");
    },
    // Both paths reach Extracting once a Proof of Loss lands in S3.
    upload: () => {
      setUploadPct(0);
      setStage("uploading");
    },
    decide: (key: string, d: Decision) => {
      setDecisions((prev) => ({ ...prev, [key]: d }));
      setSubmitErrors([]);
    },
    acceptWhere: (pred: (f: FieldState) => boolean) => {
      setDecisions((prev) => {
        const next = { ...prev };
        for (const f of fields)
          if (f.decision.status === "pending" && pred(f))
            next[f.def.key] = { status: "accepted", value: f.decision.value };
        return next;
      });
    },
    submit: () => {
      const errors: string[] = [];
      const pending = fields.filter((f) => f.decision.status === "pending").length;
      if (pending > 0) errors.push(`${pending} field(s) not yet accepted or corrected.`);
      for (const f of fields)
        if (f.def.required !== null && f.decision.value === "")
          errors.push(`${f.def.label} is required.`);
      if (scenario.duplicate !== null && !dupAck) errors.push("Acknowledge the Likely Duplicate.");
      setSubmitErrors(errors);
      if (errors.length === 0) setStage("reviewed");
    },
  };
}

function initialDecisions(key: ScenarioKey): Record<string, Decision> {
  const s = SCENARIOS[key];
  const out: Record<string, Decision> = {};
  for (const def of FIELDS)
    out[def.key] = {
      status: "pending",
      value: s.extraction?.[def.key]?.value ?? s.formValues?.[def.key] ?? "",
    };
  return out;
}

function fmt(n: number) {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD" });
}
