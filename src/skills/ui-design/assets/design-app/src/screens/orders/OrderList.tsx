import { useEffect, useReducer } from "react";
import {
  ApiError,
  type LiveStatus,
  type Order,
  type OrderEvent,
  type OrdersApi,
  type Page,
} from "../../contract/orders";
import { OrderListView, type Change, type ListState, type ReadyList } from "./OrderListView";

// The order list's behaviour: load the first page, say so when it is slow, retry, load more, and
// apply the live stream (each message once, by seq; a known order is replaced, a new one counted).
// A developer can keep the reducer as it is and swap OrdersApi for the real client.

export const PAGE_SIZE = 50;
export const SLOW_MS = 3_000;
export const SETTLE_MS = 10_000;

export interface ListModel {
  view: ListState;
  attempt: number;
  seq: number;
}

export type ListAction =
  | { type: "loaded"; page: Page<Order> }
  | { type: "failed"; error: unknown }
  | { type: "slow" }
  | { type: "retry" }
  | { type: "more" }
  | { type: "moreLoaded"; page: Page<Order> }
  | { type: "moreFailed" }
  | { type: "event"; event: OrderEvent }
  | { type: "live"; status: LiveStatus }
  | { type: "settle" };

export const initialList: ListModel = { view: { kind: "loading", slow: false }, attempt: 0, seq: 0 };

export function listReducer(model: ListModel, action: ListAction): ListModel {
  const view = model.view;
  switch (action.type) {
    case "loaded":
      return { ...model, view: loaded(action.page) };
    case "failed":
      return { ...model, view: { kind: "error", retryable: retryable(action.error) } };
    case "slow":
      return view.kind === "loading" ? { ...model, view: { kind: "loading", slow: true } } : model;
    case "retry":
      return { ...model, view: { kind: "loading", slow: false }, attempt: model.attempt + 1 };
    case "event":
      if (view.kind !== "ready" || action.event.seq <= model.seq) {
        return model;
      }
      return { ...model, seq: action.event.seq, view: applyEvent(view, action.event) };
    default:
      return view.kind === "ready" ? { ...model, view: readyReducer(view, action) } : model;
  }
}

function readyReducer(view: ReadyList, action: ListAction): ReadyList {
  switch (action.type) {
    case "more":
      return { ...view, more: "loading" };
    case "moreLoaded": {
      const known = new Set(view.orders.map((order) => order.id));
      const added = action.page.items.filter((order) => !known.has(order.id));
      return {
        ...view,
        orders: [...view.orders, ...added],
        total: action.page.total,
        nextCursor: action.page.next_cursor,
        more: "idle",
      };
    }
    case "moreFailed":
      return { ...view, more: "failed" };
    case "live":
      return { ...view, live: action.status };
    case "settle":
      return { ...view, changes: {} };
    default:
      return view;
  }
}

function loaded(page: Page<Order>): ReadyList {
  return {
    kind: "ready",
    orders: page.items,
    total: page.total,
    nextCursor: page.next_cursor,
    more: "idle",
    live: "connecting",
    changes: {},
  };
}

function retryable(error: unknown): boolean {
  return !(error instanceof ApiError) || error.retryable;
}

function applyEvent(view: ReadyList, event: OrderEvent): ReadyList {
  const id = event.order.id;
  const index = view.orders.findIndex((order) => order.id === id);
  if (index === -1) {
    if (event.type !== "order.created") {
      return view;
    }
    return {
      ...view,
      orders: [event.order, ...view.orders],
      total: view.total + 1,
      changes: { ...view.changes, [id]: "new" },
    };
  }
  const change: Change = view.changes[id] === "new" ? "new" : "updated";
  return {
    ...view,
    orders: view.orders.with(index, event.order),
    changes: { ...view.changes, [id]: change },
  };
}

export function useOrderList(api: OrdersApi) {
  const [model, dispatch] = useReducer(listReducer, initialList);
  const ready = model.view.kind === "ready";
  const changed = model.view.kind === "ready" ? Object.keys(model.view.changes).length : 0;

  useEffect(() => {
    const controller = new AbortController();
    const slow = setTimeout(() => dispatch({ type: "slow" }), SLOW_MS);
    api
      .listOrders({ limit: PAGE_SIZE }, controller.signal)
      .then(
        (page) => {
          if (!controller.signal.aborted) {
            dispatch({ type: "loaded", page });
          }
        },
        (error: unknown) => {
          if (!controller.signal.aborted) {
            dispatch({ type: "failed", error });
          }
        },
      )
      .finally(() => clearTimeout(slow));
    return () => {
      controller.abort();
      clearTimeout(slow);
    };
  }, [api, model.attempt]);

  useEffect(() => {
    if (!ready) {
      return undefined;
    }
    return api.watchOrders(
      (event) => dispatch({ type: "event", event }),
      (status) => dispatch({ type: "live", status }),
    );
  }, [api, ready]);

  useEffect(() => {
    if (changed === 0) {
      return undefined;
    }
    const timer = setTimeout(() => dispatch({ type: "settle" }), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [changed]);

  function loadMore() {
    const view = model.view;
    if (view.kind !== "ready" || view.nextCursor === null || view.more === "loading") {
      return;
    }
    dispatch({ type: "more" });
    api.listOrders({ limit: PAGE_SIZE, cursor: view.nextCursor }).then(
      (page) => dispatch({ type: "moreLoaded", page }),
      () => dispatch({ type: "moreFailed" }),
    );
  }

  return { state: model.view, retry: () => dispatch({ type: "retry" }), loadMore };
}

export interface OrderListProps {
  api: OrdersApi;
  onOpen: (id: string) => void;
}

export function OrderList({ api, onOpen }: OrderListProps) {
  const { state, retry, loadMore } = useOrderList(api);
  return (
    <OrderListView
      state={state}
      pageSize={PAGE_SIZE}
      onOpen={onOpen}
      onRetry={retry}
      onLoadMore={loadMore}
    />
  );
}
