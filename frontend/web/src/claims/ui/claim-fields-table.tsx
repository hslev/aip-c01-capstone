import type { ClaimField } from "../hooks/use-claim";
import { FIELD_NAMES } from "./field-names";
import { displayValue } from "./field-value";

// The fields of a Claim whose document hasn't been read yet, which are the ones the
// Adjuster typed. Once it has been, its Review shows all of them.
export function ClaimFieldsTable({ fields }: { fields: readonly ClaimField[] }) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="border-b text-muted-foreground">
        <tr>
          <th scope="col" className="py-2 pr-4 font-medium">
            Field
          </th>
          <th scope="col" className="py-2 font-medium">
            As typed
          </th>
        </tr>
      </thead>
      <tbody>
        {fields.map(({ field, raw, normalised }) => (
          <tr key={field} className="border-b">
            <th scope="row" className="py-1.5 pr-4 font-medium">
              {FIELD_NAMES[field]}
            </th>
            <td className="py-1.5 break-words">{displayValue(field, normalised ?? raw ?? "")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
