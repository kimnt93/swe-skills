import type { LiveStatus, OrderDetail } from "../../contract/orders";
import {
  Badge,
  Card,
  Columns,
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
  formatCountry,
  formatDate,
  formatMoney,
  statusLabel,
  statusTone,
} from "./format";

// One order as a pure view. useOrderDetail produces the state; the gallery passes it by hand.

export type DetailState =
  | { kind: "loading"; slow: boolean }
  | { kind: "error"; reason: "missing" | "failed" }
  | { kind: "ready"; order: OrderDetail; live: LiveStatus; changed: boolean };

export interface OrderDetailViewProps {
  state: DetailState;
  onBack: () => void;
  onRetry: () => void;
}

export function OrderDetailView({ state, onBack, onRetry }: OrderDetailViewProps) {
  const back = { label: "All orders", onPress: onBack };
  switch (state.kind) {
    case "loading":
      return (
        <Screen title="Order" back={back}>
          <Loading slow={state.slow} />
        </Screen>
      );
    case "error":
      return (
        <Screen title="Order" back={back}>
          <LoadFailed reason={state.reason} onBack={onBack} onRetry={onRetry} />
        </Screen>
      );
    case "ready":
      return <Ready order={state.order} changed={state.changed} back={back} />;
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
          The order is taking longer than usual. It appears here as soon as it arrives.
        </Notice>
      ) : null}
      <Skeleton label="Loading the order" rows={4} />
    </Stack>
  );
}

interface LoadFailedProps {
  reason: "missing" | "failed";
  onBack: () => void;
  onRetry: () => void;
}

function LoadFailed({ reason, onBack, onRetry }: LoadFailedProps) {
  if (reason === "missing") {
    return (
      <Notice
        tone="danger"
        title="This order does not exist"
        action={{ label: "Back to all orders", onPress: onBack }}
      >
        The link may be wrong, or the order was removed.
      </Notice>
    );
  }
  return (
    <Notice
      tone="danger"
      title="The order did not load"
      action={{ label: "Try again", onPress: onRetry }}
    >
      The server did not answer. Check the connection and try again.
    </Notice>
  );
}

interface ReadyProps {
  order: OrderDetail;
  changed: boolean;
  back: { label: string; onPress: () => void };
}

function Ready({ order, changed, back }: ReadyProps) {
  const status = (
    <Badge label={statusLabel[order.status]} tone={statusTone[order.status]} announce />
  );
  return (
    <Screen title={`Order #${order.number}`} back={back} aside={status}>
      {changed ? (
        <Notice title={`${statusLabel[order.status]} just now`}>
          The status changed while this order was open.
        </Notice>
      ) : null}
      <Columns main={<Items order={order} />} side={<About order={order} />} />
    </Screen>
  );
}

function Items({ order }: { order: OrderDetail }) {
  return (
    <Stack gap={3}>
      <Heading>{formatCount(order.lines.length, "line", "lines")}</Heading>
      <List label="Lines">
        {order.lines.map((line, index) => (
          <ListRow
            key={`${index}-${line.sku}`}
            title={line.name}
            subtitle={`SKU ${line.sku}`}
            meta={`${line.quantity} × ${formatMoney(line.unit_price)}`}
            trailing={
              <Text variant="number" weight="medium">
                {formatMoney(line.total)}
              </Text>
            }
          />
        ))}
      </List>
      <Card>
        <Stack direction="row" justify="between" align="center" gap={3} wrap>
          <Text weight="bold">Total, {formatCount(order.item_count, "item", "items")}</Text>
          <Text variant="number" weight="bold">
            {formatMoney(order.total)}
          </Text>
        </Stack>
      </Card>
    </Stack>
  );
}

function About({ order }: { order: OrderDetail }) {
  const address = order.shipping_address;
  return (
    <Card>
      <Stack gap={4}>
        <Stack gap={1}>
          <Heading>Customer</Heading>
          <Text>{order.customer.name}</Text>
          <Text tone="muted">{order.customer.email}</Text>
        </Stack>
        <Stack gap={1}>
          <Heading>Ship to</Heading>
          <Text>{address.name}</Text>
          {address.lines.map((line) => (
            <Text key={line}>{line}</Text>
          ))}
          <Text>{`${address.city} ${address.postal_code}`}</Text>
          <Text>{formatCountry(address.country)}</Text>
        </Stack>
        <Stack gap={1}>
          <Heading>Placed</Heading>
          <Text>{formatDate(order.created_at)}</Text>
        </Stack>
        <Stack gap={1}>
          <Heading>Note</Heading>
          <Text tone={order.note ? "default" : "muted"}>{order.note ?? "No note"}</Text>
        </Stack>
      </Stack>
    </Card>
  );
}
