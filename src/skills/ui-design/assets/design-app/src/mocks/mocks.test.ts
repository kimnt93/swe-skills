import { ApiError, type LiveStatus, type OrderDetail, type OrderEvent } from "../contract/orders";
import { createMockOrdersApi, orderPage } from "./api";
import { createLiveFeed } from "./live";
import {
  NOW,
  edgeCaseOrders,
  isoTime,
  largeOrders,
  makeOrders,
  orderChanges,
  readyOrders,
} from "./orders";

function cents(amount: string): number {
  return Math.round(Number(amount) * 100);
}

describe("mock orders", () => {
  it("are the same for the same seed, and differ for another", () => {
    expect(makeOrders(5, 1)).toEqual(makeOrders(5, 1));
    expect(makeOrders(5, 2)).not.toEqual(makeOrders(5, 1));
  });

  it("keep their first values, so an upgrade of the generator cannot change every state unseen", () => {
    const first = readyOrders().slice(0, 3);
    expect(first.map((order) => [order.number, order.customer.name, order.total.amount])).toEqual(
      FIRST_READY_ORDERS,
    );
  });

  it("add their lines up to the total and the item count", () => {
    for (const order of [...readyOrders(), ...edgeCaseOrders()]) {
      const total = order.lines.reduce((sum, line) => sum + cents(line.total.amount), 0);
      const items = order.lines.reduce((sum, line) => sum + line.quantity, 0);
      expect(cents(order.total.amount)).toBe(total);
      expect(order.item_count).toBe(items);
    }
  });

  it("are newest first, placed before now, in every status, at example.com", () => {
    const orders = readyOrders();
    const times = orders.map((order) => order.created_at);
    expect(times).toEqual([...times].sort().reverse());
    expect(times.every((time) => time <= isoTime(NOW))).toBe(true);
    expect(new Set(orders.map((order) => order.status))).toEqual(
      new Set(["pending", "paid", "shipped", "cancelled"]),
    );
    expect(orders.every((order) => order.customer.email.endsWith("@example.com"))).toBe(true);
  });

  it("put every edge case on the first page of the large set", () => {
    const orders = largeOrders();
    const firstPage = orderPage(orders, { limit: 50 }).items.map((order) => order.id);
    expect(orders).toHaveLength(2_000);
    expect(new Set(orders.map((order) => order.id)).size).toBe(2_000);
    for (const order of edgeCaseOrders()) {
      expect(firstPage).toContain(order.id);
    }
    const totals = edgeCaseOrders().map((order) => order.total.amount);
    expect(totals).toContain("0.00");
    expect(totals).toContain("9999999990.00");
  });
});

describe("orderChanges", () => {
  it("makes a new order, then pays the newest pending one, and writes both to the store", () => {
    const store = readyOrders();
    const pending = store.find((order) => order.status === "pending");
    const next = orderChanges(store, 7, () => NOW);
    const created = next();
    const paid = next();
    expect(created).toMatchObject({ type: "order.created", seq: 1, order: { status: "pending" } });
    expect(paid).toMatchObject({ type: "order.updated", seq: 2, order: { id: pending?.id } });
    expect(store[0]?.id).toBe(created.order.id);
    expect(store.find((order) => order.id === pending?.id)?.status).toBe("paid");
  });
});

describe("the mock API", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("pages newest first with a cursor until the last page", () => {
    const orders = makeOrders(5, 1);
    const first = orderPage(orders, { limit: 2 });
    const last = orderPage(orders, { limit: 2, cursor: "4" });
    expect(first.items.map((order) => order.id)).toEqual([orders[0]?.id, orders[1]?.id]);
    expect(first).toMatchObject({ total: 5, next_cursor: "2" });
    expect(last).toMatchObject({ total: 5, next_cursor: null });
  });

  it("answers after its latency", async () => {
    const api = createMockOrdersApi({ orders: makeOrders(3, 1), latencyMs: 500 });
    let answered = false;
    const page = api.listOrders({ limit: 10 }).then((result) => {
      answered = true;
      return result;
    });
    await vi.advanceTimersByTimeAsync(499);
    expect(answered).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect((await page).items).toHaveLength(3);
  });

  it("throws the API's 404 for an order that does not exist", async () => {
    const api = createMockOrdersApi({ orders: [] });
    const order = api.getOrder("ord_none").catch((error: unknown) => error);
    await vi.advanceTimersByTimeAsync(400);
    expect(await order).toMatchObject({ status: 404, code: "not_found", retryable: false });
  });

  it("fails the answers its scenario names, and does not count cancelled calls", async () => {
    const api = createMockOrdersApi({
      orders: makeOrders(3, 1),
      failure: (answer) =>
        answer === 0 ? new ApiError(503, "unavailable", "unavailable", true) : undefined,
    });
    const controller = new AbortController();
    const cancelled = api.listOrders({ limit: 10 }, controller.signal).catch((error) => error);
    controller.abort();
    const failed = api.listOrders({ limit: 10 }).catch((error: unknown) => error);
    await vi.advanceTimersByTimeAsync(400);
    expect(await cancelled).toMatchObject({ name: "AbortError" });
    expect(await failed).toBeInstanceOf(ApiError);
    const retried = api.listOrders({ limit: 10 });
    await vi.advanceTimersByTimeAsync(400);
    expect((await retried).items).toHaveLength(3);
  });

  it("never answers when the scenario hangs", async () => {
    const api = createMockOrdersApi({ orders: [], failure: () => "hang" });
    let settled = false;
    api.listOrders({ limit: 10 }).finally(() => {
      settled = true;
    });
    await vi.advanceTimersByTimeAsync(60_000);
    expect(settled).toBe(false);
  });
});

describe("the live feed", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  function record(options: Parameters<typeof createLiveFeed>[1]) {
    const store: OrderDetail[] = readyOrders();
    const log: (LiveStatus | number)[] = [];
    const stop = createLiveFeed(orderChanges(store, 7, () => NOW), options)(
      (event: OrderEvent) => log.push(event.seq),
      (status) => log.push(status),
    );
    return { log, stop };
  }

  it("opens, sends a message every interval and repeats every nth", async () => {
    const { log } = record({ everyMs: 1_000, connectMs: 100, repeatEvery: 2 });
    await vi.advanceTimersByTimeAsync(99);
    expect(log).toEqual([]);
    await vi.advanceTimersByTimeAsync(1 + 3_000);
    expect(log).toEqual(["open", 1, 2, 2, 3]);
  });

  it("drops after some messages and reopens", async () => {
    const { log } = record({ everyMs: 1_000, connectMs: 100, dropAfter: 1, reconnectMs: 500 });
    await vi.advanceTimersByTimeAsync(100 + 1_000 + 1_000 + 500 + 1_000);
    expect(log).toEqual(["open", 1, "reconnecting", "open", 2]);
  });

  it("sends nothing after it is stopped", async () => {
    const { log, stop } = record({ everyMs: 1_000, connectMs: 100 });
    await vi.advanceTimersByTimeAsync(1_100);
    stop();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(log).toEqual(["open", 1]);
  });
});

// Written from the first run; a generator upgrade that changes them changes every screenshot.
const FIRST_READY_ORDERS = [
  ["10024", "Lizzie Harber", "423.75"],
  ["10023", "Daija Cronin", "24.78"],
  ["10022", "Bo Harris", "1061.76"],
];
