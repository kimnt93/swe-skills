import { ApiError, type OrdersApi } from "../contract/orders";
import { createMockOrdersApi } from "./api";
import { largeOrders, readyOrders } from "./orders";

// The clickable prototype runs on one of these: /?scenario=<name>. The gallery shows each state
// frozen; a scenario shows how the screen gets into the state and out of it.

const unavailable = () => new ApiError(503, "unavailable", "The service is unavailable", true);

export const scenarios = {
  ready: () => createMockOrdersApi({ orders: readyOrders(), live: { everyMs: 20_000 } }),
  loading: () => createMockOrdersApi({ orders: readyOrders(), failure: () => "hang" }),
  empty: () => createMockOrdersApi({ orders: [], live: { everyMs: 20_000 } }),
  error: () =>
    createMockOrdersApi({
      orders: readyOrders(),
      failure: (answer) => (answer === 0 ? unavailable() : undefined),
    }),
  slow: () => createMockOrdersApi({ orders: readyOrders(), latencyMs: 6_000 }),
  large: () => createMockOrdersApi({ orders: largeOrders(), latencyMs: 800 }),
  realtime: () =>
    createMockOrdersApi({ orders: readyOrders(), live: { everyMs: 2_000, repeatEvery: 3 } }),
  reconnecting: () =>
    createMockOrdersApi({
      orders: readyOrders(),
      live: { everyMs: 3_000, dropAfter: 1, reconnectMs: 6_000 },
    }),
} satisfies Record<string, () => OrdersApi>;

export type ScenarioName = keyof typeof scenarios;

export function isScenario(name: string): name is ScenarioName {
  return Object.hasOwn(scenarios, name);
}
