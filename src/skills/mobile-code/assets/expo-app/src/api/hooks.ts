import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { clearToken, readToken, saveToken } from "../storage/token";
import { api } from "./index";
import { ApiError } from "./client";
import type { Product, Quote } from "./models";

/** Retry what is worth retrying (a retryable ApiError, a network failure) twice, never a 4xx the user must fix. */
function worthRetrying(attempt: number, error: Error): boolean {
  return attempt < 2 && (!(error instanceof ApiError) || error.retryable);
}

export function useProducts() {
  return useQuery({
    queryKey: ["products"],
    queryFn: () => api.get<Product[]>("/v1/products"),
    staleTime: 30_000,
    retry: worthRetrying,
  });
}

export function useCreateQuote() {
  return useMutation({
    mutationFn: (input: { quantity: number; coupon: string }) => api.post<Quote>("/v1/quotes", input),
  });
}

export function useSignedIn() {
  return useQuery({ queryKey: ["session"], queryFn: async () => (await readToken()) !== null });
}

export function useSignIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { token } = await api.post<{ token: string }>("/v1/session", {});
      await saveToken(token);
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["session"] }),
  });
}

export function useSignOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: clearToken,
    onSuccess: () => client.invalidateQueries({ queryKey: ["session"] }),
  });
}
