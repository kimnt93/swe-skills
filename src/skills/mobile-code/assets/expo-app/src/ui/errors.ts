import { ApiError } from "../api/client";

/** What the user can do about an error, in words; the code is for logs and tests. */
export function describeError(error: unknown): { text: string; retryable: boolean } {
  if (error instanceof ApiError) {
    if (error.code === "network") return { text: "No connection. Check the network and try again.", retryable: true };
    return { text: error.message, retryable: error.retryable };
  }
  return { text: "Something went wrong.", retryable: false };
}
