import type { ClaimDetail } from "../hooks/use-claim";
import { useSettlement } from "../hooks/use-settlement";
import { DamagedItems } from "./damaged-items";
import { failureText, WAKING_TEXT } from "./failure-text";
import { warningText } from "./review-text";
import { SettlementFacts } from "./settlement-facts";
import { settlementWarningText } from "./settlement-text";
import { Warnings } from "./warnings";

// What a Reviewed Claim is settled on: facts about the building, and what was damaged.
// Once a settlement is proposed, it can only be read.
export function Settlement({ claim }: { claim: ClaimDetail }) {
  const settlement = useSettlement(claim);
  const { contents, warnings, failure, isLoading, isWaiting } = settlement;
  return (
    <>
      <Warnings
        texts={[
          ...claim.warnings.map((warning) => warningText(warning, claim)),
          ...warnings.map(settlementWarningText),
        ]}
      />
      <output className="text-sm empty:hidden">
        {isLoading && (isWaiting ? WAKING_TEXT : "Loading the settlement…")}
      </output>
      {failure !== null && (
        <p role="alert" className="text-destructive">
          {failureText(failure)}
        </p>
      )}
      {contents !== undefined && (
        <>
          <SettlementFacts claim={claim} settlement={settlement} />
          <DamagedItems settlement={settlement} />
        </>
      )}
    </>
  );
}
