Closes #12

## Why
Support agents need to find an order and see what is in it, at the desk and on a phone; the order screens had no
design, and the orders API does not exist yet.

## What changed
Version 2 at 7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f: the screenshots are the `design-shots` artifact of its CI run.

| Screen | States |
|---|---|
| order list (`/gallery/order-list/<state>`) | ready, loading, empty, error, slow, large, realtime, reconnecting |
| order page (`/gallery/order-detail/<state>`) | ready, loading, error, missing, slow, large, realtime; empty: none, an order always has a line |

- **Since version 1:** the list rows lose their borders and gain space (the owner: "calmer"); the order total is the
  large number style; the browse diff shows the list and the order page states moved, nothing else.
- **Contract:** `src/contract/orders.ts` is the proposal for the orders API: list with a cursor, one order, and a live
  stream of `order.created` and `order.updated` with a `seq`.
- **Gap:** the list needs `item_count` on every order; the API must send it, not the client count the lines.
- **Porting:** the list is a `FlatList` on phones; `Columns` on the order page becomes one column under the desktop
  breakpoint, by window width.
- **Dropped:** a board by status, tried in the prototype; with 2,000 orders a column scrolls out of reach.

## Scope
The two order screens and what they need of the design system: two tokens and the `Badge` primitive. No product code;
the real screens are built under playbook-build after the acceptance.

## Blast radius
The design repository only: no product repository, no API call, nothing deployed.

## Verification
- **Unit tests:** `npm test`: 66 passed (mock data, reducers with fake timers, every state of the gallery).
- **Functional tests:** `make shots`, in CI on this head: 45 screenshots (15 states at 3 widths) with no axe violation and
  no overflow, and 7 flows through the prototype (open and back, retry, slow, live, paid, missing, gallery) passed.
- `make verify`: exit 0 in CI on this head; the handoff check printed no finding.
- `browse_states.py . --url http://127.0.0.1:3000 --baseline .design/v1`: 45 states, 0 problems, 14 changed from
  version 1 (the list and the order page), as intended.

Created: Designer (example)
