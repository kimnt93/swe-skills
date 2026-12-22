# Server state on a phone

The API client, the envelope and `ApiError` are the web's ([api-client](../../ts-code/references/api-client.md)); the
template's `src/api/client.ts` adds one case: a failed connection is an `ApiError` with code `network`, `retryable: true`.
React Query holds server state; do not copy it into another store.

## Tell React Query about the phone

A phone is not a browser tab. Two events matter and React Query does not see either by itself (`src/query.ts`):

- **Foreground:** `AppState` changes to `active` -> `focusManager.setFocused(true)`, so stale queries refetch when the user
  comes back to the app. Without it, data stays as old as the last time the app was open.
- **Connectivity:** NetInfo -> `onlineManager.setOnline(...)`. Offline, queries **pause** (`fetchStatus: "paused"`) instead
  of failing, and resume on reconnect (`refetchOnReconnect`).

Call `watchDevice()` once in the root layout and return its cleanup.

## Offline is a state, not an error

| State | `useQuery` says | The screen shows |
|---|---|---|
| first load | `isPending` and `fetchStatus: "fetching"` | a spinner with an accessible label |
| offline before any data | `isPending` and `fetchStatus: "paused"` | "You are offline. The prices load when the connection is back." (info, no retry button) |
| failed, worth a retry | `isError`, `error.retryable` | the message and a **Try again** button |
| failed, not worth a retry (4xx the user must fix) | `isError`, not retryable | the message, no retry |
| ready | `data` | the data (and a refresh indicator while `isFetching`) |
| offline after data | `data` still there | keep showing it; a small "offline" notice is enough |

- **Retry what is worth retrying:** a `retryable` `ApiError` or a network failure, twice, with the default back-off;
  never a 4xx. The template's `worthRetrying` does it.
- **Mutations are not retried by default** and are not queued offline: a quote, an order or a payment is sent once, shows
  its busy state (a button with `busy`, which also stops a double tap) and its error. An action that must survive offline
  needs an idempotency key (the **make-operations-idempotent** principle) and a design the owner agrees to.
- `staleTime` says how long data counts as fresh (30 s in the template); `gcTime` how long unused data is kept.
- Pull to refresh: `refreshControl` on the list calling `refetch()`.

## Long lists and paging

- `useInfiniteQuery` with a cursor from the API, `FlatList` `onEndReached` (with `onEndReachedThreshold` about 0.5) calling
  `fetchNextPage()` only when `hasNextPage && !isFetchingNextPage`, and a footer spinner.
- Flatten the pages for the list (`data.pages.flatMap(...)`), keep `keyExtractor` stable across pages, and de-duplicate by id
  when pages can overlap.
- Do not fetch everything to filter on the phone: ask the API.

## Money and ids

Amounts stay strings from the API to the screen and back (`"29.97"`); sums happen on the server, or in integer cents in a
test double. The template's `showMoney` shows the string and the currency code; use `Intl.NumberFormat` for symbols only
after checking the JavaScript engine has it for the locales you ship, and never parse a price into a float to add it.

## Errors in the UI

Map the `ApiError` code to words the user can act on (`describeError`): no connection, try again; the server's message for
a 4xx; a generic line for the rest, with the details to the error tracker (`service-errors`), never on screen. Never put a
token, an email or a response body into a log line.
