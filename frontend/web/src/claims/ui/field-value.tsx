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

// What the document says, letter for letter. Only a signature goes by a name: it has no
// text, and its `true` is the reader's answer. Of a document that couldn't be read,
// nobody can say what isn't on it.
export function AsWritten({
  field,
  written,
  wasRead,
}: {
  field: FieldKey;
  written: string | null;
  wasRead: boolean;
}) {
  if (written === null) {
    return <Missing>{wasRead ? "Not on the page" : "Not read"}</Missing>;
  }
  return field === "signature_present" ? displayValue(field, written) : written;
}
