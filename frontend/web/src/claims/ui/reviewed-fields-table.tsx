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
    <tr className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 border-b py-2 @wide:table-row">
      <th scope="row" className="font-medium @wide:py-1.5 @wide:pr-4">
        {FIELD_NAMES[field]}
      </th>
      <td className="wrap-anywhere @max-wide:order-1 @max-wide:col-span-2 @wide:py-1.5 @wide:pr-4">
        {value === null ? <Missing>Blank</Missing> : displayValue(field, value)}
      </td>
      <td className="@wide:py-1.5 @wide:pr-4">
        {decision === "accept" ? "Accepted" : "Corrected"}
      </td>
      <td className="wrap-anywhere before:text-muted-foreground before:content-['As_written:_'] @max-wide:order-2 @max-wide:col-span-2 @wide:py-1.5 @wide:before:content-none">
        <AsWritten field={field} written={written} wasRead={wasRead} />
      </td>
    </tr>
  );
}

// A Claim after its Review: the value of each field that counts from now on, beside
// what the document says. Each row is a small block of its own where four columns don't fit.
export function ReviewedFieldsTable({
  claim: { reviewed, fields, extractionFailure },
}: {
  claim: ClaimDetail;
}) {
  const written = (field: ReviewedField["field"]) =>
    fields.find((value) => value.field === field && value.origin === "extraction")?.raw ?? null;
  return (
    <div className="@container">
      <table className="block w-full text-left text-sm @wide:table">
        <thead className="sr-only border-b text-muted-foreground @wide:not-sr-only">
          <tr>
            {HEADINGS.map((heading) => (
              <th key={heading} scope="col" className="py-2 pr-4 font-medium">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="block @wide:table-row-group">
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
    </div>
  );
}
