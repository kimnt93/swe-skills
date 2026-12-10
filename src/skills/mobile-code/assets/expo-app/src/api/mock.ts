// A mock of the API behind the real client: the same envelope, the same paths, no network. The app uses it while
// EXPO_PUBLIC_API_BASE_URL is not set (EXPO_PUBLIC_* values are compiled into the bundle: public, never a secret).
// Scenarios make the states reachable on a device: "slow" (answers after 3 s), "error" (products always fail, retryable),
// "flaky" (the first products call fails, a retry works).
import type { Fetch } from "./client";
import { fromCents, toCents } from "../lib/money";

export type Scenario = "" | "slow" | "error" | "flaky";

const PRODUCTS = [
  { id: "p1", name: "Widget", price: "9.99", currency: "EUR" },
  { id: "p2", name: "Gadget", price: "24.50", currency: "EUR" },
  { id: "p3", name: "Gizmo", price: "3.25", currency: "EUR" },
  { id: "p4", name: "Doohickey", price: "120.00", currency: "EUR" },
];

function envelope(status: number, data: unknown, code = "", message = "ok", retryable = false): Response {
  const body = { success: status < 400, status_code: status, message, data, error: { code, retryable } };
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

export function createMockFetch(scenario: Scenario = "", delayMs = 250): Fetch {
  let productCalls = 0;
  return async (input, init) => {
    const path = input.replace(/^https?:\/\/[^/]+/, "");
    const method = init?.method ?? "GET";
    await new Promise((resolve) => setTimeout(resolve, scenario === "slow" ? 3000 : delayMs));

    if (method === "GET" && path === "/v1/products") {
      productCalls += 1;
      if (scenario === "error" || (scenario === "flaky" && productCalls === 1)) {
        return envelope(503, null, "unavailable", "the price service is busy", true);
      }
      return envelope(200, PRODUCTS);
    }
    if (method === "POST" && path === "/v1/quotes") {
      const { quantity, coupon } = JSON.parse(String(init?.body ?? "{}")) as { quantity?: number; coupon?: string };
      if (!Number.isInteger(quantity) || (quantity as number) < 1 || (quantity as number) > 99) {
        return envelope(422, null, "bad_quantity", "quantity must be 1 to 99");
      }
      const subtotal = toCents("9.99") * (quantity as number);
      // SAVE10 takes 10 percent off, rounded half up, in integer cents
      const discount = coupon?.trim().toUpperCase() === "SAVE10" ? Math.floor((subtotal + 5) / 10) : 0;
      return envelope(200, { total: fromCents(subtotal - discount), discount: fromCents(discount), currency: "EUR" });
    }
    if (method === "POST" && path === "/v1/session") {
      return envelope(200, { token: "mock-session-token" });
    }
    return envelope(404, null, "not_found", `no mock for ${method} ${path}`);
  };
}
