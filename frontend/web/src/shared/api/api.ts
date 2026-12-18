// The typed interface every feature reads server data through. Today only the
// in-memory fake implements it; #12 adds the HTTP implementation over the
// generated client, which parses responses with Zod (never casts).

export type ClaimSummary = {
  readonly id: string;
  // Model-generated text: render it only through `ModelOutput`.
  readonly summary: string;
};

export type Api = {
  readonly listClaims: () => Promise<readonly ClaimSummary[]>;
};
