# Realtime and the mock API

## The mock API

`createMockOrdersApi(options)` implements the contract over a copy of a set, in memory. No request leaves the page.

| Option | Does | Default |
|---|---|---|
| `orders` | the set it serves; the live feed adds to and changes it | required |
| `latencyMs` | the delay of every answer | 400 |
| `failure(n)` | what answer `n` is instead: an `ApiError`, `"hang"` (never answers) or nothing | always answers |
| `live` | the live feed's timing (below) | open and quiet |
| `seed` | the seed of the items the live feed creates | 7 |

- **Failures are decided when the answer is due,** counting only answers given: a call cancelled through its
  `AbortSignal` is not counted. So a screen that starts a load twice (React's strict mode does in development) still
  meets "the first answer fails".
- **Cancel rejects at once** with an `AbortError` and clears the timer; an already cancelled signal never starts one.
- **Errors are the contract's:** an unknown id is `ApiError(404, "not_found", ..., false)`; an outage is `503`,
  retryable.
- **Paging is the API's:** newest first, a cursor to the next page, `next_cursor: null` on the last.
- **The mock's clock starts at `now`** and runs with real time, so an item created live is "just now".

## The live feed

`createLiveFeed(next, options)` stands in for a WebSocket or server-sent events, on timers:

| Option | Does |
|---|---|
| `connectMs` | the time to open, and to reopen after a drop (300 ms) |
| `everyMs` | the time between messages |
| `repeatEvery` | sends every nth message twice: delivery is at least once |
| `dropAfter`, `reconnectMs` | drops after that many messages and reopens after that long |
| `limit` | stops after that many messages |

`next()` makes the next message from the store, the way the server would: a new item, then a change to an existing one
(pay the newest pending order), each with the next `seq`. The status callback reports `open` and `reconnecting`; the
returned function stops every timer.

The screen applies a message once by its `seq`, marks what changed and settles the marks after a while: that logic is
the screen's, tested with the feed's duplicates and drops, and it moves to the real app unchanged.

## Scenarios

One mock API per state the prototype can show, by name (`src/mocks/scenarios.ts`):

```ts
error: () => createMockOrdersApi({
  orders: readyOrders(),
  failure: (answer) => (answer === 0 ? unavailable() : undefined),  // the first answer fails, the retry works
}),
reconnecting: () => createMockOrdersApi({
  orders: readyOrders(),
  live: { everyMs: 3_000, dropAfter: 1, reconnectMs: 6_000 },
}),
```

`/?scenario=error` runs the prototype on it; the scenario stays in the address while the owner clicks through.

## Testing time

- **Unit tests** use fake timers: `vi.useFakeTimers()`, then `await act(() => vi.advanceTimersByTimeAsync(ms))` per
  step, so the effects that start timers run before the next advance.
- **Playwright** fixes the page's clock: `page.clock.install({ time: now })` for a flow that waits (slow, live), and
  `page.clock.setFixedTime(now)` for a frozen screenshot. Never sleep for real time in a test.
