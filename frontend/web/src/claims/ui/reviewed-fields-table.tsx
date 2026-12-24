import type { ClaimDetail, ReviewedField } from "../hooks/use-claim";
import { FIELD_NAMES } from "./field-names";
import { AsWritten, displayValue, Missing } from "./field-value";

const HEADINGS = ["Field", "Value", "Decision", "As written"] as const;

function Row({
  reviewed: { field, value, decision },
  written,
  wasRead,
}: {
  reviewed: ReviewedField;
  written: string | null;
  wasRead: boolean;
}) {
  return (
    <tr className="border-b">
      <th scope="row" className="py-1.5 pr-4 font-medium">
        {FIELD_NAMES[field]}
      </th>
      <td className="py-1.5 pr-4 break-words">
        {value === null ? <Missing>Blank</Missing> : displayValue(field, value)}
      </td>
      <td className="py-1.5 pr-4">{decision === "accept" ? "Accepted" : "Corrected"}</td>
      <td className="py-1.5 break-words">
        <AsWritten field={field} written={written} wasRead={wasRead} />
      </td>
    </tr>
  );
}

// A Claim after its Review: the value of each field that counts from now on, beside
// what the document says.
export function ReviewedFieldsTable({
  claim: { reviewed, fields, extractionFailure },
}: {
  claim: ClaimDetail;
}) {
  const written = (field: ReviewedField["field"]) =>
    fields.find((value) => value.field === field && value.origin === "extraction")?.raw ?? null;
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
        {reviewed.map((value) => (
          <Row
            key={value.field}
            reviewed={value}
            written={written(value.field)}
            wasRead={extractionFailure === null}
          />
        ))}
      </tbody>
    </table>
  );
}
