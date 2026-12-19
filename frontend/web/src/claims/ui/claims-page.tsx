import { ModelOutput } from "@/shared/model-output";
import { Button } from "@/shared/ui/button";

import { useClaims } from "../hooks/use-claims";

// Placeholder: #12 replaces it with the first claims use case.
export function ClaimsPage() {
  const claims = useClaims();

  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">Claims</h1>
      <Button variant="outline">Upload claim document</Button>
      <ul className="flex flex-col gap-2">
        {claims.data?.map((claim) => (
          <li key={claim.id}>
            <ModelOutput text={claim.summary} />
          </li>
        ))}
      </ul>
    </section>
  );
}
