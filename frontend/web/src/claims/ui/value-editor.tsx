import type { ComponentProps } from "react";

import { Input } from "@/shared/ui/input";
import { NativeSelect, NativeSelectOption } from "@/shared/ui/native-select";

import type { FieldKey } from "../hooks/use-claim";
import { FIELD_CHOICES } from "./field-choices";

type ControlProps = Pick<
  ComponentProps<"input">,
  "aria-label" | "aria-invalid" | "aria-describedby" | "disabled"
>;

// A field's value, to change in place: a list where only some codes are allowed, and
// text everywhere else, because the API reads dates and amounts as people write them.
export function ValueEditor({
  field,
  value,
  onChange,
  ...control
}: ControlProps & {
  field: FieldKey;
  value: string;
  onChange: (value: string) => void;
}) {
  const choices = FIELD_CHOICES[field];
  if (choices === undefined) {
    return (
      <Input
        {...control}
        className="h-8 @wide:min-w-76"
        autoComplete="off"
        value={value}
        onChange={(event) => {
          onChange(event.currentTarget.value);
        }}
      />
    );
  }
  return (
    <NativeSelect
      {...control}
      size="sm"
      // As wide as its longest choice in any font, which a cell alone wouldn't allow for.
      className="w-max min-w-76"
      value={value}
      onChange={(event) => {
        onChange(event.currentTarget.value);
      }}
    >
      <NativeSelectOption value="">Blank</NativeSelectOption>
      {Object.entries(choices).map(([code, name]) => (
        <NativeSelectOption key={code} value={code}>
          {name}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}
