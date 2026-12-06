import {
  ApiError,
  type Order,
  type OrderDetail,
  type OrderQuery,
  type OrdersApi,
  type Page,
} from "../contract/orders";
import { createLiveFeed, type LiveOptions } from "./live";
import { NOW, orderChanges, toOrder } from "./orders";

// OrdersApi over an in-memory store: the API's answers, paging and errors, after a delay. No
// request leaves the page. A scenario (scenarios.ts) picks the delay, the failures and the stream.

export interface MockApiOptions {
  orders: readonly OrderDetail[];
  /** ms before each answer; default 400 */
  latencyMs?: number;
  /** what answer n (from 0, cancelled calls not counted) is instead: an error, or no answer */
  failure?: (answer: number) => ApiError | "hang" | undefined;
  /** the live stream; without it the stream opens and stays quiet */
  live?: LiveOptions;
  /** seed of the orders the stream creates; default 7 */
  seed?: number;
}

/** One page of `orders` (newest first); the cursor is the offset of the next page. */
export function orderPage(orders: readonly OrderDetail[], query: OrderQuery): Page<Order> {
  const matching = query.status ? orders.filter((order) => order.status === query.status) : orders;
  const start = query.cursor ? Number(query.cursor) : 0;
  const end = start + query.limit;
  return {
    items: matching.slice(start, end).map(toOrder),
    total: matching.length,
    next_cursor: end < matching.length ? String(end) : null,
  };
}

export function createMockOrdersApi(options: MockApiOptions): OrdersApi {
  const store = [...options.orders];
  const latency = options.latencyMs ?? 400;
  // The mock world's clock starts at design.json's "now" and runs from there.
  const started = Date.now();
  const clock = () => new Date(NOW.getTime() + Date.now() - started);
  let answered = 0;

  function answer<T>(make: () => T, signal?: AbortSignal): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      const cancelled = () => new DOMException("The request was cancelled", "AbortError");
      if (signal?.aborted) {
        reject(cancelled());
        return;
      }
      const cancel = () => {
        clearTimeout(timer);
        reject(cancelled());
      };
      const timer = setTimeout(() => {
        signal?.removeEventListener("abort", cancel);
        const failure = options.failure?.(answered);
        answered += 1;
        if (failure === "hang") {
          return;
        }
        if (failure) {
          reject(failure);
          return;
        }
        try {
          resolve(make());
        } catch (error) {
          reject(error instanceof Error ? error : new Error(String(error)));
        }
      }, latency);
      signal?.addEventListener("abort", cancel, { once: true });
    });
  }

  function getOrder(id: string): OrderDetail {
    const order = store.find((candidate) => candidate.id === id);
    if (!order) {
      throw new ApiError(404, "not_found", `order ${id} not found`, false);
    }
    return order;
  }

  return {
    listOrders: (query, signal) => answer(() => orderPage(store, query), signal),
    getOrder: (id, signal) => answer(() => getOrder(id), signal),
    watchOrders: createLiveFeed(
      orderChanges(store, options.seed ?? 7, clock),
      options.live ?? { everyMs: 1_000, limit: 0 },
    ),
  };
}
