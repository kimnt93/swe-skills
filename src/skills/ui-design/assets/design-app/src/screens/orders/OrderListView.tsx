import type { LiveStatus, Order } from "../../contract/orders";
import {
  Badge,
  Button,
  Card,
  Heading,
  List,
  ListRow,
  Notice,
  Screen,
  Skeleton,
  Stack,
  Text,
} from "../../primitives";
import {
  formatCount,
  formatDate,
  formatMoney,
  formatNumber,
  liveLabel,
  liveTone,
  statusLabel,
  statusTone,
} from "./format";

// The order list as a pure view: everything it shows comes from `state`. useOrderList produces
// the state from the API; the gallery passes each state of design.json by hand.

export type Change = "new" | "updated";

export interface ReadyList {
  kind: "ready";
  orders: Order[];
  total: number;
  nextCursor: string | null;
  more: "idle" | "loading" | "failed";
  live: LiveStatus;
  /** Orders that arrived or changed in the last seconds, by id. */
  changes: Readonly<Record<string, Change>>;
}

export type ListState =
  | { kind: "loading"; slow: boolean }
  | { kind: "error"; retryable: boolean }
  | ReadyList;

export interface OrderListViewProps {
  state: ListState;
  pageSize: number;
  onOpen: (id: string) => void;
  onRetry: () => void;
  onLoadMore: () => void;
}

const changeLabel: Record<Change, string> = { new: "New", updated: "Updated" };

export function OrderListView(props: OrderListViewProps) {
  const { state } = props;
  const live =
    state.kind === "ready" ? (
      <Badge label={liveLabel[state.live]} tone={liveTone[state.live]} announce />
    ) : undefined;
  return (
    <Screen title="Orders" aside={live}>
      <Body {...props} />
    </Screen>
  );
}

function Body({ state, pageSize, onOpen, onRetry, onLoadMore }: OrderListViewProps) {
  switch (state.kind) {
    case "loading":
      return <Loading slow={state.slow} />;
    case "error":
      return <LoadFailed retryable={state.retryable} onRetry={onRetry} />;
    case "ready":
      if (state.orders.length === 0) {
        return <NoOrders />;
      }
      return <Orders state={state} pageSize={pageSize} onOpen={onOpen} onLoadMore={onLoadMore} />;
    default: {
      const unknown: never = state;
      return unknown;
    }
  }
}

function Loading({ slow }: { slow: boolean }) {
  return (
    <Stack gap={4}>
      {slow ? (
        <Notice title="Still loading">
          Orders are taking longer than usual. They appear here as soon as they arrive.
        </Notice>
      ) : null}
      <Skeleton label="Loading orders" rows={6} />
    </Stack>
  );
}

function LoadFailed({ retryable, onRetry }: { retryable: boolean; onRetry: () => void }) {
  if (!retryable) {
    return (
      <Notice tone="danger" title="Orders cannot be shown">
        Something is broken on our side and trying again will not help. Contact support if it lasts.
      </Notice>
    );
  }
  return (
    <Notice
      tone="danger"
      title="Orders did not load"
      action={{ label: "Try again", onPress: onRetry }}
    >
      The server did not answer. Check the connection and try again.
    </Notice>
  );
}

function NoOrders() {
  return (
    <Card>
      <Stack gap={2}>
        <Heading>No orders yet</Heading>
        <Text tone="muted">
          When a customer places an order, it appears here at once, without a reload.
        </Text>
      </Stack>
    </Card>
  );
}

interface OrdersProps {
  state: ReadyList;
  pageSize: number;
  onOpen: (id: string) => void;
  onLoadMore: () => void;
}

function Orders({ state, pageSize, onOpen, onLoadMore }: OrdersProps) {
  const remaining = state.total - state.orders.length;
  return (
    <Stack gap={4}>
      <Text tone="muted" announce>
        {summary(state)}
      </Text>
      <List label="Orders">
        {state.orders.map((order) => {
          const change = state.changes[order.id];
          return (
            <ListRow
              key={order.id}
              title={order.customer.name}
              subtitle={`Order #${order.number} · ${formatDate(order.created_at)}`}
              meta={formatCount(order.item_count, "item", "items")}
              highlight={change !== undefined}
              onPress={() => onOpen(order.id)}
              trailing={
                <>
                  {change ? <Badge label={changeLabel[change]} tone="info" /> : null}
                  <Badge label={statusLabel[order.status]} tone={statusTone[order.status]} />
                  <Text variant="number" weight="medium">
                    {formatMoney(order.total)}
                  </Text>
                </>
              }
            />
          );
        })}
      </List>
      {state.more === "failed" ? (
        <Notice tone="danger" title="More orders did not load">
          The server did not answer. Try again.
        </Notice>
      ) : null}
      {state.nextCursor !== null && remaining > 0 ? (
        <Stack align="start">
          <Button
            label={
              state.more === "loading"
                ? "Loading…"
                : `Show ${formatCount(Math.min(pageSize, remaining), "more order", "more orders")}`
            }
            variant="secondary"
            disabled={state.more === "loading"}
            onPress={onLoadMore}
          />
        </Stack>
      ) : null}
    </Stack>
  );
}

function summary(state: ReadyList): string {
  const shown = state.orders.length;
  const count =
    shown < state.total
      ? `Showing ${formatNumber(shown)} of ${formatCount(state.total, "order", "orders")}`
      : formatCount(state.total, "order", "orders");
  const changes = Object.values(state.changes);
  const added = changes.filter((change) => change === "new").length;
  const updated = changes.length - added;
  const parts = [added > 0 ? `${added} new` : "", updated > 0 ? `${updated} updated` : ""];
  const recent = parts.filter(Boolean).join(", ");
  return recent ? `${count} · ${recent} just now` : count;
}
