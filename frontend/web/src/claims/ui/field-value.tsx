import type { FieldKey } from "../hooks/use-claim";
import { FIELD_CHOICES } from "./field-choices";

export function Missing({ children }: { children: string }) {
  return <span className="text-muted-foreground">{children}</span>;
}

// Rounded down, so that nothing shows as reaching a limit it doesn't.
export function percent(confidence: number): string {
  return `${Math.floor(confidence * 100)} %`;
}

// Canonical text as people read it: a code by its name, the rest as it is.
export function displayValue(field: FieldKey, value: string): string {
  return FIELD_CHOICES[field]?.[value] ?? value;
}
