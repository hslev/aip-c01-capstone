// One value the server wants changed: a JSON pointer into the request, and a code.
export type FieldProblem = { readonly path: string; readonly code: string };

// Why a call failed. The first six kinds are the error categories every API
// answers with (docs/adr/0003); the last two exist only in the browser.
export type ApiFailure =
  | { readonly kind: "InvalidInput"; readonly errors: readonly FieldProblem[] }
  | {
      readonly kind:
        | "NotFound"
        | "Conflict"
        | "Forbidden"
        | "Unavailable"
        | "UpstreamFailed"
        // No valid token any more: reloading leads to the sign-in page.
        | "SignedOut"
        // A server bug, or an answer that breaks the contract.
        | "Unexpected";
    };

// The only error an api implementation rejects with.
export class ApiError extends Error {
  readonly failure: ApiFailure;

  constructor(failure: ApiFailure, options?: ErrorOptions) {
    super(`API call failed: ${failure.kind}`, options);
    this.name = "ApiError";
    this.failure = failure;
  }
}

// What went wrong, for any value a query or mutation reports as its error.
export function failureOf(error: unknown): ApiFailure {
  return error instanceof ApiError ? error.failure : { kind: "Unexpected" };
}
