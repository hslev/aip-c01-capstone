import type { ClaimField, FieldKey } from "../hooks/use-claim";
import { FIELD_NAMES } from "./field-names";

// Their values are codes, such as `single_family`.
const CODED: ReadonlySet<FieldKey> = new Set(["cause_of_loss", "building_type", "occupancy"]);

function Missing({ children }: { children: string }) {
  return <span className="text-muted-foreground">{children}</span>;
}

function ReadAs({ field, raw, normalised }: ClaimField) {
  if (normalised !== null) {
    return CODED.has(field) ? normalised.replaceAll("_", " ") : normalised;
  }
  return <Missing>{raw === null ? "Blank" : "Can't be read"}</Missing>;
}

// Rounded down, so that nothing shows as reaching a limit it doesn't.
function percent(confidence: number): string {
  return `${Math.floor(confidence * 100)} %`;
}

const HEADINGS = ["Field", "As written", "Read as", "Confidence"] as const;

// Every field of a Claim, one row per source: what the Adjuster typed and what was
// read from the Proof of Loss.
export function ClaimFieldsTable({ fields }: { fields: readonly ClaimField[] }) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="border-b text-muted-foreground">
        <tr>
          {HEADINGS.map((heading) => (
            <th key={heading} scope="col" className="py-2 pr-4 font-medium">
              {heading}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {fields.map((value) => (
          <tr key={`${value.field} ${value.origin}`} className="border-b">
            <th scope="row" className="py-1.5 pr-4 font-medium">
              {FIELD_NAMES[value.field]}
            </th>
            <td className="py-1.5 pr-4 break-words">
              {value.raw ?? <Missing>Not on the page</Missing>}
            </td>
            <td className="py-1.5 pr-4 break-words">
              <ReadAs {...value} />
            </td>
            <td className="py-1.5 tabular-nums">
              {value.confidence === null ? (
                <Missing>{value.origin === "form" ? "Typed" : "Unknown"}</Missing>
              ) : (
                percent(value.confidence)
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
