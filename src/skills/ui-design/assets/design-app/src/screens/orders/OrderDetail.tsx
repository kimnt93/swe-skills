import { useEffect, useReducer } from "react";
import {
  ApiError,
  type LiveStatus,
  type OrderDetail as Detail,
  type OrderEvent,
  type OrdersApi,
} from "../../contract/orders";
import { SLOW_MS } from "./OrderList";
import { OrderDetailView, type DetailState } from "./OrderDetailView";

// One order's behaviour: load it, say so when it is slow, tell a missing order from a failed
// load, retry, and apply live changes to this order (each message once, by seq).

export interface DetailModel {
  view: DetailState;
  attempt: number;
  seq: number;
}

export type DetailAction =
  | { type: "loaded"; order: Detail }
  | { type: "failed"; error: unknown }
  | { type: "slow" }
  | { type: "retry" }
  | { type: "event"; event: OrderEvent }
  | { type: "live"; status: LiveStatus };

export const initialDetail: DetailModel = {
  view: { kind: "loading", slow: false },
  attempt: 0,
  seq: 0,
};

export function detailReducer(model: DetailModel, action: DetailAction): DetailModel {
  const view = model.view;
  switch (action.type) {
    case "loaded":
      return {
        ...model,
        view: { kind: "ready", order: action.order, live: "connecting", changed: false },
      };
    case "failed": {
      const missing = action.error instanceof ApiError && action.error.status === 404;
      return { ...model, view: { kind: "error", reason: missing ? "missing" : "failed" } };
    }
    case "slow":
      return view.kind === "loading" ? { ...model, view: { kind: "loading", slow: true } } : model;
    case "retry":
      return { ...model, view: { kind: "loading", slow: false }, attempt: model.attempt + 1 };
    case "event": {
      if (view.kind !== "ready" || action.event.seq <= model.seq) {
        return model;
      }
      const seen = { ...model, seq: action.event.seq };
      if (action.event.order.id !== view.order.id) {
        return seen;
      }
      const order = { ...view.order, ...action.event.order };
      const changed = view.changed || order.status !== view.order.status;
      return { ...seen, view: { ...view, order, changed } };
    }
    case "live":
      return view.kind === "ready" ? { ...model, view: { ...view, live: action.status } } : model;
    default: {
      const unknown: never = action;
      return unknown;
    }
  }
}

export function useOrderDetail(api: OrdersApi, id: string) {
  const [model, dispatch] = useReducer(detailReducer, initialDetail);
  const ready = model.view.kind === "ready";

  useEffect(() => {
    const controller = new AbortController();
    const slow = setTimeout(() => dispatch({ type: "slow" }), SLOW_MS);
    api
      .getOrder(id, controller.signal)
      .then(
        (order) => {
          if (!controller.signal.aborted) {
            dispatch({ type: "loaded", order });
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
  }, [api, id, model.attempt]);

  useEffect(() => {
    if (!ready) {
      return undefined;
    }
    return api.watchOrders(
      (event) => dispatch({ type: "event", event }),
      (status) => dispatch({ type: "live", status }),
    );
  }, [api, ready]);

  return { state: model.view, retry: () => dispatch({ type: "retry" }) };
}

export interface OrderDetailProps {
  api: OrdersApi;
  id: string;
  onBack: () => void;
}

export function OrderDetail({ api, id, onBack }: OrderDetailProps) {
  const { state, retry } = useOrderDetail(api, id);
  return <OrderDetailView state={state} onBack={onBack} onRetry={retry} />;
}
