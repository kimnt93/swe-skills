// The data contract of the order screens: what the API will send and which calls the screens make.
// Field names and value types are the API's JSON, exactly: snake_case names, ids and money as
// strings, times as ISO 8601 in UTC. A developer implements OrdersApi over HTTP and the live
// stream; the design implements it with mock data (src/mocks).

export type OrderStatus = "pending" | "paid" | "shipped" | "cancelled";

/** An amount as the API sends it: a decimal string, never a float, with its ISO 4217 currency. */
export interface Money {
  amount: string;
  currency: string;
}

export interface Customer {
  id: string;
  name: string;
  email: string;
}

export interface Order {
  id: string;
  number: string;
  customer: Customer;
  status: OrderStatus;
  total: Money;
  item_count: number;
  created_at: string;
  updated_at: string;
}

export interface OrderLine {
  sku: string;
  name: string;
  quantity: number;
  unit_price: Money;
  total: Money;
}

export interface Address {
  name: string;
  lines: string[];
  city: string;
  postal_code: string;
  /** ISO 3166-1 alpha-2 */
  country: string;
}

export interface OrderDetail extends Order {
  lines: OrderLine[];
  note: string | null;
  shipping_address: Address;
}

/** GET /v1/orders?status=&limit=&cursor=; newest first */
export interface OrderQuery {
  status?: OrderStatus;
  limit: number;
  cursor?: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  next_cursor: string | null;
}

/** What the API client throws for an error answer, as the envelope's error gives it. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryable: boolean;

  constructor(status: number, code: string, message: string, retryable: boolean) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryable = retryable;
  }
}

/** One message of the live stream. seq grows by one per message; a repeated seq is a repeat. */
export type OrderEvent =
  | { type: "order.created"; seq: number; order: Order }
  | { type: "order.updated"; seq: number; order: Order };

export type LiveStatus = "connecting" | "open" | "reconnecting" | "closed";

export interface OrdersApi {
  /** GET /v1/orders. An aborted signal cancels the request; the promise then rejects. */
  listOrders(query: OrderQuery, signal?: AbortSignal): Promise<Page<Order>>;
  /** GET /v1/orders/{id}; ApiError 404 not_found when there is none. */
  getOrder(id: string, signal?: AbortSignal): Promise<OrderDetail>;
  /** The live stream of order changes; returns the function that stops listening. */
  watchOrders(
    onEvent: (event: OrderEvent) => void,
    onStatus: (status: LiveStatus) => void,
  ): () => void;
}
