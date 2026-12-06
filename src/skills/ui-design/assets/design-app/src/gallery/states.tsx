import type { ReactNode } from "react";
import type { OrderDetail } from "../contract/orders";
import { orderPage } from "../mocks/api";
import { NOW, edgeCaseOrders, largeOrders, orderChanges, readyOrders } from "../mocks/orders";
import { detailReducer, initialDetail, type DetailModel } from "../screens/orders/OrderDetail";
import { OrderDetailView, type DetailState } from "../screens/orders/OrderDetailView";
import { PAGE_SIZE, initialList, listReducer, type ListModel } from "../screens/orders/OrderList";
import { OrderListView, type ListState } from "../screens/orders/OrderListView";

// Every state of design.json, frozen: the gallery shows them and e2e/shots.spec.ts captures them
// at every width. A state is built by the screen's own reducer from mock data, so every state
// here is one the app can reach.

export interface GalleryEntry {
  render: () => ReactNode;
  /** The clickable prototype in the scenario that leads to this state. */
  prototype: string;
}

const ignore = () => undefined;

function list(state: ListState): ReactNode {
  return (
    <OrderListView
      state={state}
      pageSize={PAGE_SIZE}
      onOpen={ignore}
      onRetry={ignore}
      onLoadMore={ignore}
    />
  );
}

function detail(state: DetailState): ReactNode {
  return <OrderDetailView state={state} onBack={ignore} onRetry={ignore} />;
}

function find(orders: OrderDetail[], test: (order: OrderDetail) => boolean, what: string) {
  const order = orders.find(test);
  if (!order) {
    throw new Error(`the mock orders have no ${what}`);
  }
  return order;
}

function listOf(orders: readonly OrderDetail[]): ListModel {
  const page = orderPage(orders, { limit: PAGE_SIZE });
  const loaded = listReducer(initialList, { type: "loaded", page });
  return listReducer(loaded, { type: "live", status: "open" });
}

function listRealtime(): ListState {
  const store = readyOrders();
  let model = listOf(store);
  const next = orderChanges(store, 7, () => NOW);
  const created = next();
  const paid = next();
  const again = next();
  // The stream sends its third message twice, as it may after a reconnect: it counts once.
  for (const event of [created, paid, again, again]) {
    model = listReducer(model, { type: "event", event });
  }
  return model.view;
}

function detailOf(order: OrderDetail): DetailModel {
  const loaded = detailReducer(initialDetail, { type: "loaded", order });
  return detailReducer(loaded, { type: "live", status: "open" });
}

const readyDetail = () =>
  find(readyOrders(), (order) => order.note !== null && order.lines.length >= 3, "noted order");
const pendingDetail = () =>
  find(readyOrders(), (order) => order.status === "pending", "pending order");
const largeDetail = () =>
  find(edgeCaseOrders(), (order) => order.lines.length === 40, "order with 40 lines");

function detailRealtime(): DetailState {
  const store = readyOrders();
  let model = detailOf(pendingDetail());
  const next = orderChanges(store, 7, () => NOW);
  // The first message is a new order (another order: ignored), the second pays this one.
  for (const event of [next(), next()]) {
    model = detailReducer(model, { type: "event", event });
  }
  return model.view;
}

export const gallery: Record<string, Record<string, GalleryEntry>> = {
  "order-list": {
    ready: { render: () => list(listOf(readyOrders()).view), prototype: "/" },
    loading: {
      render: () => list({ kind: "loading", slow: false }),
      prototype: "/?scenario=loading",
    },
    empty: { render: () => list(listOf([]).view), prototype: "/?scenario=empty" },
    error: { render: () => list({ kind: "error", retryable: true }), prototype: "/?scenario=error" },
    slow: { render: () => list({ kind: "loading", slow: true }), prototype: "/?scenario=slow" },
    large: { render: () => list(listOf(largeOrders()).view), prototype: "/?scenario=large" },
    realtime: { render: () => list(listRealtime()), prototype: "/?scenario=realtime" },
    reconnecting: {
      render: () =>
        list(listReducer(listOf(readyOrders()), { type: "live", status: "reconnecting" }).view),
      prototype: "/?scenario=reconnecting",
    },
  },
  "order-detail": {
    ready: {
      render: () => detail(detailOf(readyDetail()).view),
      prototype: `/orders/${readyDetail().id}`,
    },
    loading: {
      render: () => detail({ kind: "loading", slow: false }),
      prototype: `/orders/${readyDetail().id}?scenario=loading`,
    },
    error: {
      render: () => detail({ kind: "error", reason: "failed" }),
      prototype: `/orders/${readyDetail().id}?scenario=error`,
    },
    missing: {
      render: () => detail({ kind: "error", reason: "missing" }),
      prototype: "/orders/ord_does_not_exist",
    },
    slow: {
      render: () => detail({ kind: "loading", slow: true }),
      prototype: `/orders/${readyDetail().id}?scenario=slow`,
    },
    large: {
      render: () => detail(detailOf(largeDetail()).view),
      prototype: `/orders/${largeDetail().id}?scenario=large`,
    },
    realtime: {
      render: () => detail(detailRealtime()),
      prototype: `/orders/${pendingDetail().id}?scenario=realtime`,
    },
  },
};
