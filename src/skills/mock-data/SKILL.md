---
name: mock-data
description: "Mock data for a design or a frontend that has no API yet, or must not call it: the data contract as TypeScript types that match the future API; typed fixtures from a seeded faker with the clock fixed, so every run shows the same data; a mock API behind the contract with latency, failures and cancellation; realtime simulators on timers (a mock socket or event stream that opens, sends, repeats, drops and reconnects); named scenarios; and edge-case sets (long, right-to-left and unbroken text, zero and huge amounts, thousands of rows). Never a real API, never real customer data. Use when a design or a prototype needs data or states such as loading, error, slow, large or realtime, or when a contract for an API still to be built is needed."
metadata:
  group: language
  summary: "Seeded, typed mock data: the API contract, a mock API, realtime simulators, edge-case sets"
---

# Mock data

The data of a design, built so that every run shows the same thing and every state can be reached on purpose. The
template of the `ui-design` skill has all of it, tested, for an orders example: copy the shape, not the orders.

| File | Holds | Read |
|---|---|---|
| `src/contract/<area>.ts` | the API's types and the calls the screens make, as an interface | [contract](references/contract.md) |
| `src/mocks/<area>.ts` | seeded builders, the ready, edge-case and large sets, the changes the live feed sends | [fixtures](references/fixtures.md) |
| `src/mocks/api.ts` | the contract over an in-memory store: latency, paging, errors, cancellation | [realtime and the mock API](references/realtime.md) |
| `src/mocks/live.ts` | the live stream on timers: open, send, repeat, drop, reopen | [realtime and the mock API](references/realtime.md) |
| `src/mocks/scenarios.ts` | one named mock API per state the prototype can show | [realtime and the mock API](references/realtime.md) |

## How to work

1. **Contract first.** Write the types as the API sends them, and the calls as an interface. An API that exists: take
   them from its OpenAPI file. One that does not: the contract is the input of its issue (the `api-contract` skill).
2. **Fixtures.** A builder per type from a seeded faker, then the named sets: ready, edge cases, large.
3. **The mock API** implements the contract over a copy of a set, with the delays and failures a scenario asks for.
4. **The live feed** sends the changes a real stream would: new items, changed items, duplicates, drops.
5. **Scenarios:** one mock API per state, picked by `?scenario=<name>` in the prototype.
6. **Tests** (`src/mocks/mocks.test.ts`): same seed same data, sums that add up, the first values pinned, paging,
   failures, cancellation and every timer of the feed.

## Rules that always apply

- **Never a real API or real data.** No `fetch`, socket, event source, `XMLHttpRequest`, beacon, environment variable
  or `http` address in the app; the handoff check fails them. Names come from the faker, e-mail addresses end in
  `example.com`, and no image loads from a server.
- **Deterministic:** a fixed seed per set, the faker's reference date at `now` from `design.json`, no `Math.random()`
  or `Date.now()` in the data, the faker version pinned, the first values pinned in a test.
- **Realistic and consistent:** the totals are the sums of the lines, counts match lists, statuses come in the
  proportions a real day has, times are before `now`.
- **The contract's shapes exactly:** the API's field names (often `snake_case`), ids and money as strings, times in ISO
  8601 UTC. A view never gets a shape the API will not send.
- **Screens never import mocks.** The app shell and the gallery wire a mock API into the screens; the screens know only
  the contract, so the real client replaces the mock without touching them. The check fails a mock import in a screen.
