import { ModelOutput } from "@/shared/model-output";

import { useClaims } from "../hooks/use-claims";

// The page an Adjuster lands on after signing in.
export function ClaimsPage() {
  const claims = useClaims();

  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">My Claims</h1>
      {claims.data?.length === 0 && <p>You have no claims yet.</p>}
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
