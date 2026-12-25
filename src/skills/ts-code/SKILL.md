---
name: ts-code
description: "Write, change, review or test frontend TypeScript: a Next.js page, a Vite + React app, a component, a form, an API call, a UI bug, Vitest or Playwright tests, the image. House versions and tested templates."
metadata:
  group: language
  summary: "Frontends: Next.js (App Router) or Vite + React + TypeScript, with tested templates"
---

# TypeScript frontends

| The app | Use | Template |
|---|---|---|
| public or SEO pages, server-side data fetching, a backend-for-frontend, auth on the server | **Next.js** (App Router) | `assets/nextjs` |
| a dashboard, an internal tool, an app behind login, anything that is a single page app | **Vite + React** | `assets/vite-react` |

The backend is a Go/Fiber API (`go-code`); a frontend never talks to a database or Kafka. A phone or tablet app (Expo,
React Native) is the `mobile-code` skill, which builds on this one.

## How to work

1. **The project's conventions win.** Read `package.json`, the lockfile (npm or pnpm: keep the one the repo has),
   `tsconfig.json`, the router and the API client. The defaults here are for new code.
2. **Read the page that matches the request**, and start a new app from the template: both pass typecheck, lint, unit
   tests, the production build and Playwright.
3. **Types from the API:** generate them from the service's `/docs/openapi.json`
   (`npm run api:types`); never hand-write a response type the OpenAPI file already defines.
4. **Work inside-out:** API types, client call, data hook or server function, components, page or route.
5. **Verify** what you changed: `npm run typecheck && npm run lint`, its tests (`npm test -- <file>`) and, for anything a
   user can see, its Playwright test (`npm run e2e -- <file>`). All of them and the build run
   [once, in CI](../build-slot/SKILL.md#steps). Report what ran.

| The request | Read |
|---|---|
| a new app, versions, tsconfig, ESLint | [stack](references/stack.md) |
| Next.js: server and client components, route handlers | [nextjs](references/nextjs.md) |
| Vite: routes, React Query, client state | [vite-react](references/vite-react.md) |
| an API call: types, the envelope, errors, auth headers | [api-client](references/api-client.md) |
| tests, mocking the API | [testing](references/testing.md) |
| amounts, limits, rounding, state changes, retries, duplicates, permissions | the [logic-proof](../logic-proof/SKILL.md) skill |
| components, hooks, props, names | [readable-code](references/readable-code.md) |
| the image, `/healthz`, build-time and run-time settings | [deploy](references/deploy.md) |
| error reports, logs, traces | `service-errors`, `service-logging`, `service-tracing` |

## House rules

- **Strict TypeScript:** `strict`, `noUncheckedIndexedAccess`; no `any`, no `@ts-ignore`
  (`@ts-expect-error` only with a reason); no non-null `!` on API data.
- **Server state lives in one place:** React Query (Vite) or server components and route handlers
  (Next.js). No copying API data into global client state.
- **The envelope is handled once,** in the API client: components get `data` or a typed `ApiError`
  with `code` and `retryable`, and render a real error state for it.
- **Money and quantities from the API are strings or integers;** never do arithmetic on prices in
  floating point in the browser. Format with `Intl.NumberFormat`.
- **Secrets never reach the browser:** only `NEXT_PUBLIC_*` / `VITE_*` values are public, and they
  are compiled in; anything secret stays on the server (route handlers, server components) or in the API.
- **Accessible by default:** semantic elements, labels on inputs, `getByRole` in tests.
