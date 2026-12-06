# The data contract

`src/contract/<area>.ts` is what the screens need from the API and nothing else: the shapes it sends and the calls the
screens make. It is the part of the design the API and its client are built against, so write it as the API's JSON is,
not as a view would like it.

## Shapes

- **Field names as the API sends them** (`created_at`, `next_cursor`), not renamed for the view.
- **Ids are strings,** opaque: never parse one or do arithmetic on it.
- **Money is a decimal string with its currency** (`{ "amount": "1061.76", "currency": "USD" }`): never a float.
  Format it with `Intl.NumberFormat`, passing the string itself.
- **Times are ISO 8601 in UTC** (`2026-03-02T09:00:00Z`); the view picks the zone when it formats.
- **Codes for countries and currencies** (ISO 3166-1, ISO 4217); the view turns them into names with `Intl`.
- **Nullable means `null`**, optional means the key may be missing: say which, per field.
- **Lists page with a cursor:** `{ items, total, next_cursor }`; `next_cursor` is `null` on the last page.
- **Errors** as the client throws them: `ApiError` with `status`, a stable `code` and `retryable`. The view decides its
  copy and its retry from `code` and `retryable`, never from the message.
- **Live messages** carry a `type`, a sequence number `seq` and the full changed item, so a duplicate or a message
  after a reconnect applies once.

## Calls

One interface the screens get through their props, with a mock and later a real implementation:

```ts
export interface OrdersApi {
  listOrders(query: OrderQuery, signal?: AbortSignal): Promise<Page<Order>>;
  getOrder(id: string, signal?: AbortSignal): Promise<OrderDetail>;
  /** Calls onEvent per message and onStatus per connection change; returns the function that stops it. */
  watchOrders(onEvent: (event: OrderEvent) => void, onStatus: (status: LiveStatus) => void): () => void;
}
```

Every call that waits takes an `AbortSignal`, so a screen that closes cancels what it started.

## Against the real API

- **The API exists:** generate or copy the types from its OpenAPI file and keep the names; a field the design needs
  and the API lacks is a gap, listed in the design PR for the API's owner.
- **The API does not exist yet:** this contract is the proposal. The design PR says so, and the build card that follows
  turns it into the API's issue (the `api-contract` skill), so the API is built to it, or the change is agreed.

The handoff PR lists the contract file and every gap; the developers implement the interface over HTTP and the live
stream, and the screens move to the real app unchanged.
