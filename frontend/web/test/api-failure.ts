import { ApiError, type ApiFailure } from "@/shared/api";

// An api method that always fails this way, to put over a fake's own.
export function failWith(failure: ApiFailure): () => Promise<never> {
  return () => Promise.reject(new ApiError(failure));
}
