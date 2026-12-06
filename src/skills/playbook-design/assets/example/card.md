Lane: design
Wave: 1
Difficulty: medium (two screens and every state on the existing design system, and a new data contract)
Priority: medium

## Goal
A design of the order list and the order page, accepted by the owner, that a support agent uses to find an order and
see what is in it: every state of both screens at desktop, tablet and mobile widths, on mock data.

## Read first
- `README.md`
- `design.json`
- `src/tokens/tokens.ts`
- `src/primitives/index.ts`

## Owned files (create or change only these)
- `design.json`
- `src/contract/orders.ts` (new)
- `src/mocks/orders.ts`, `src/mocks/api.ts`, `src/mocks/live.ts`, `src/mocks/scenarios.ts` and `src/mocks/mocks.test.ts` (new)
- `src/screens/orders/` (new), with its unit tests
- `src/gallery/states.tsx`
- `src/primitives/` and `src/tokens/`, only for what the two screens need
- `e2e/flow.spec.ts`

## Forbidden
- every file not listed above (report a needed change in the PR text instead)
- a real API, real customer data, a remote font, script or image
- dependency files and lock files unless the card says so

## Notes
- Users: support agents, on a laptop at the desk, on a phone away from it.
- The orders API does not exist yet: the contract in this design is its proposal.
- The web app (Vite) and the phone app (React Native) are built from it; the desktop app (Tauri) later.
- One design; the owner iterates on it.

## Done when (run from the repository root on the committed head)
- **Unit tests:** `npm test` (the mock data, the reducers, every state of the gallery)
- **Functional tests:** `make shots` (every state at every width with the axe audit, and the flows through the prototype)
- `make verify`

## Branch and PR
- Branch `ord-10/order-screens` from `main`; commits `feat(ord-10): <summary>`; open a PR to `main`; do not merge it.

Created: CEO (example)
