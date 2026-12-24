import { type ReactNode, type SubmitEvent, useId, useState } from "react";

import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";
import { NativeSelect, NativeSelectOption } from "@/shared/ui/native-select";

import type { ClaimSummary, FieldProblem } from "../hooks/use-claims";
import { parseClaimDetails, REGIONS, useOpenClaim } from "../hooks/use-open-claim";
import { failureText, WAKING_TEXT } from "./failure-text";
import { POLICY_NUMBER_HELP } from "./field-names";
import { REGION_NAMES } from "./region-names";

// Named as in the API's request, so its error paths find their field.
const FIELD_HELP = {
  policy_number: POLICY_NUMBER_HELP,
  date_of_loss: "Enter the day the flood damage happened.",
  region: "Choose where the insured property is.",
} as const;
type FieldName = keyof typeof FIELD_HELP;
const DETAIL_FIELDS = ["policy_number", "date_of_loss", "region"] as const;

function fieldsOf(problems: readonly FieldProblem[]): readonly FieldName[] {
  return DETAIL_FIELDS.filter((name) => problems.some(({ path }) => path === `/${name}`));
}

type ControlProps = {
  id: string;
  name: FieldName;
  "aria-invalid": boolean;
  "aria-describedby": string | undefined;
};

function Field({
  name,
  label,
  isInvalid,
  children,
}: {
  name: FieldName;
  label: string;
  isInvalid: boolean;
  children: (control: ControlProps) => ReactNode;
}) {
  const id = useId();
  const helpId = `${id}-help`;
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      {children({
        id,
        name,
        "aria-invalid": isInvalid,
        "aria-describedby": isInvalid ? helpId : undefined,
      })}
      {isInvalid && (
        <p id={helpId} className="text-sm text-destructive">
          {FIELD_HELP[name]}
        </p>
      )}
    </div>
  );
}

function textOf(form: FormData, name: FieldName): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}

// Puts the cursor where the first correction is needed.
function focusField(form: HTMLFormElement, name: FieldName | undefined): void {
  const control = name === undefined ? null : form.elements.namedItem(name);
  if (control instanceof HTMLElement) {
    control.focus();
  }
}

function DetailFields({ invalid }: { invalid: readonly FieldName[] }) {
  return (
    <>
      <Field
        name="policy_number"
        label="Policy number"
        isInvalid={invalid.includes("policy_number")}
      >
        {(control) => <Input {...control} autoComplete="off" />}
      </Field>
      <Field name="date_of_loss" label="Date of loss" isInvalid={invalid.includes("date_of_loss")}>
        {(control) => <Input {...control} type="date" />}
      </Field>
      <Field name="region" label="Region" isInvalid={invalid.includes("region")}>
        {(control) => (
          <NativeSelect {...control} defaultValue="">
            <NativeSelectOption value="">Choose a Region</NativeSelectOption>
            {REGIONS.map((region) => (
              <NativeSelectOption key={region} value={region}>
                {REGION_NAMES[region]}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        )}
      </Field>
    </>
  );
}

// The three details that open a Claim when there is no Proof of Loss yet.
export function ClaimDetailsForm({ onOpened }: { onOpened: (claim: ClaimSummary) => void }) {
  const openClaim = useOpenClaim({ onOpened });
  // null once the typed details passed the check in the browser.
  const [typedProblems, setTypedProblems] = useState<readonly FieldProblem[] | null>(null);

  const { failure } = openClaim;
  const refused = failure?.kind === "InvalidInput" ? failure.errors : [];
  const invalid = fieldsOf(typedProblems ?? refused);
  // A refusal shown at its fields needs no second message.
  const showsFailure = typedProblems === null && failure !== null && invalid.length === 0;

  function submit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const parsed = parseClaimDetails({
      policyNumber: textOf(form, "policy_number"),
      dateOfLoss: textOf(form, "date_of_loss"),
      region: textOf(form, "region"),
    });
    if (parsed.ok) {
      setTypedProblems(null);
      openClaim.open(parsed.details);
    } else {
      setTypedProblems(parsed.problems);
      focusField(event.currentTarget, fieldsOf(parsed.problems)[0]);
    }
  }

  return (
    // noValidate: the browser's own bubbles would hide the messages below.
    <form noValidate className="flex flex-col gap-4" onSubmit={submit}>
      <DetailFields invalid={invalid} />
      {showsFailure && (
        <p role="alert" className="text-sm text-destructive">
          {failureText(failure)}
        </p>
      )}
      <div className="flex items-center justify-end gap-4">
        <output className="text-sm text-muted-foreground">
          {openClaim.isWaiting && WAKING_TEXT}
        </output>
        <Button type="submit" disabled={openClaim.isOpening}>
          Open Claim
        </Button>
      </div>
    </form>
  );
}
