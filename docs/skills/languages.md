# Language skills

One skill per language, each a short router: it discovers the project, picks the references that match the
request, builds inside-out from tested templates in `assets/`, writes it readable, and verifies. Pick by the
job (the router does it for you):

| The job | Skill |
|---|---|
| HTTP APIs, services, Kafka consumers, workers | `go-code` (Go with Fiber v3, the default) |
| ML and data | `py-code` |
| hot paths, Rust cores for Python | `rust-code` |
| web frontends | `ts-code` (Next.js or Vite + React) |
| phone and tablet apps | `mobile-code` (Expo, React Native) |

All five share these habits: follow what the project already does before using the defaults; one config
module and secrets only from `NAME` or `NAME_FILE` with no default; layers `interfaces to application to
domain` with adapters implementing ports; raw SQL by default (an ORM only when asked, see `db-orm`); readable
code (one statement per line, short functions, multi-line SQL); report what ran and what did not.

### go-code

**What it is.** The default for every new HTTP API, service, Kafka consumer and worker. **Stack.** Fiber v3,
go-pg v10 with raw SQL, go-redis v9, confluent-kafka-go v2, AWS SDK v2 for S3/RustFS, zerolog, goose,
OpenTelemetry. **Use it when** you add an endpoint, a Postgres/Redis/Kafka/S3 adapter, scaffold a service,
write tests or refactor Go. **Say.** `/swe:go-code consume the orders topic and upsert into Postgres,
at-least-once`.

**What happens.**
1. Read `go.mod`, the layout and one sibling file per layer.
2. Pick references: `scaffold`, `stack`, `fiber-api`, `postgres`, `redis`, `kafka`, `s3`, `feature`, `test`,
   `refactor`, `readable-code`.
3. Build inside out (domain, application port, adapter, handler, composition) from `assets/template`.
4. Verify: `golangci-lint fmt --diff` and `run`, `go test -race`, the e2e tests against live infra.

**Rules enforced, not just written.** Data structs have value fields, no pointers, no `omitempty`
(`scripts/structcheck`, escape: `//structcheck:allow <reason>`); imports respect the layers
(`scripts/archcheck`: the domain imports no I/O, `application` imports only the domain, only `bootstrap`,
`cmd` and `e2e` wire everything); lines at most 100 columns, a condition at most two operands, SQL multi-line.
**Files.** `scripts/structcheck`, `scripts/archcheck` (Go, with tests), `assets/template` (a complete service:
`cmd/api`, `internal/{domain,application,infrastructure,interfaces,bootstrap,config,e2e}`, schemas, Makefile,
`.golangci.yml`), `assets/env` (Postgres, Redis, Kafka, S3 variable examples).

### py-code

**What it is.** The language for ML and data, plus Python services that serve a model in process. New HTTP
APIs are Go. **Stack.** uv, ruff, Litestar + uvicorn, msgspec at the edges, psycopg 3 with plain SQL,
redis-py asyncio, confluent-kafka, boto3, Celery, polars (never pandas). **Use it when** you train or
evaluate a model, build a feature or data pipeline, serve a model, or work with dataframes.
**Say.** `/swe:py-code train a model for next-hour request volume per customer`.

**ML reference (`ml`).** Layout `data`, `features`, `split`, `train`, `evaluate`, `artefact`, `serve`;
splits by time (train on the past, validate on the next window, test on a later one); features at time t use
only data before t; every hyperparameter and the data snapshot id in a config, every seed set, dependencies
locked; a model card saved with the model (commit, config, snapshot, row counts, split boundaries, metrics,
library versions); a model ships only if it beats the current one on the test window; serve through a batch
worker, a small Litestar service called by the Go API, or an ONNX export in Go or Rust. Tests: feature
functions on tiny frames (NaN, empty, one row), no look-ahead, a tiny train-and-evaluate run in CI, a golden
metric, serving equals training.

**Rules enforced.** PEP 8 at 79 columns; ruff with `TID251` bans `pydantic` and `pandas` (the message names
msgspec and polars); import-linter contracts enforce `api, db, messaging` above `application` above `domain`
and "the domain does no I/O" (`lint-imports`). Nothing blocking in `async def`. **Files.** `scripts/bench.py`,
`assets/template` (a service with settings, db, messaging, observability, tests), `assets/env`.

### rust-code

**What it is.** Performance. Hot paths Go or Python cannot make fast enough (tight loops, numeric kernels,
parsers), Rust cores for Python packages through PyO3, and low-latency services. Bring the baseline number
that justifies Rust. **Stack.** tokio, axum, serde, thiserror, tracing, tokio-postgres + deadpool with raw
SQL, redis, rdkafka, aws-sdk-s3, polars (pinned), pyo3 (abi3) + maturin. **Use it when** a measured hot path
moves to Rust, or you build a Python extension. **Say.** `/swe:rust-code move this rolling computation to Rust
and expose it to Python`.

**Rules.** `cargo fmt`, `clippy --all-targets --all-features -D warnings`, `unsafe_code = "forbid"`, no
`unwrap`/`expect` on external input, typed errors with stable codes. The core crate is pure (no clock, no I/O);
adapters live in `infra`; the PyO3 crate only converts types and errors and releases the GIL. `pyo3`, `numpy`,
`pyo3-polars` and `polars` versions move as one set. Live tests are `#[ignore]`d by default.
**Python-with-Rust references.** `pyrust-scaffold`, `pyrust-binding`, `pyrust-polars`, `pyrust-release`
(wheels, CI matrix, publishing). **Files.** `assets/template` (service workspace), `assets/pyrust-template`,
`assets/pyrust-polars`, `assets/env`.

### ts-code

**What it is.** Frontends. **Next.js 16 (App Router)** for server-rendered apps and a backend-for-frontend;
**Vite 8 + React 19 + TypeScript** for dashboards and internal single-page apps. **Use it when** you scaffold
an app, add a page or component, call an API, fix a UI bug, write UI tests or set up the frontend build and
deploy. **Say.** `/swe:ts-code add an orders page that lists open orders and lets me cancel one`.

**What happens.** Discover the repo (lockfile, `tsconfig`, router, API client); generate types from the Go
service's `/docs/openapi.json` (`npm run api:types`); build inside out (API client, data hook or server
function, components, route); verify with `npm run typecheck && lint && test && build`, then `npm run e2e`
(Playwright against the production build).

**Rules.** Strict TypeScript (`noUncheckedIndexedAccess`; no `any`, no `@ts-ignore`; `console` is a lint error);
server state in React Query (Vite) or server components (Next.js); the response envelope is unwrapped once in
the API client so components get data or a typed `ApiError`; money stays a string, formatted with `Intl`;
secrets never reach the browser (only `NEXT_PUBLIC_*` or `VITE_*` are public). TypeScript is pinned to 6.0
because `typescript-eslint` does not yet support 7. **References.** `stack`, `nextjs`, `vite-react`,
`api-client`, `testing`, `readable-code`, `deploy`. **Files.** `assets/vite-react` and `assets/nextjs`:
complete templates that install from their lockfile and pass typecheck, lint, unit tests, build, Playwright,
and build into Docker images that answer `/healthz` on port 3000.

### mobile-code

**What it is.** Phone and tablet apps with **Expo (React Native) and TypeScript**, the sibling of `ts-code`. **Use it when**
you scaffold an app, add a screen, call the API, fix a layout or keyboard bug, store a token, add a native module or write
tests. **Say.** `/swe:mobile-code add a screen that lists orders and works offline`.

**What happens.** Discover (the Expo SDK, `app.json`, `app/`, whether `android/` and `ios/` are committed); start from the
template; add native packages with `npx expo install` so the SDK picks their versions; build inside out (client call, data
hook, the screen's states, the route); verify with `npm run typecheck && lint && test && export`, then prove it on a device:
`mobile-build` and `mobile-testing` on Android and iOS, phone and tablet.

**Rules.** What `ts-code` says (strict TypeScript, the envelope, money as strings, readable code) plus: every control has a
role and a name (also what `mobile-testing` finds it by), touch targets of 48 dp, layout from the window, the keyboard never
covers a control, server state in React Query told about foreground and connectivity (offline is a state), a token only in
the secure store, everything in the bundle is public, `android/` and `ios/` are generated by prebuild and ignored,
permissions asked when used. Signing, store uploads, over-the-air updates and push accounts need the owner.
**References.** `stack`, `screens`, `data`, `secrets`, `native`, `testing`. **Files.** `assets/expo-app` (two screens, one
API call with loading, error, offline and ready states against a mock, a form, a secure-store token, tests; it passes
typecheck, lint, jest-expo tests and an export for Android and iOS) and `assets/quoteshop-plan.json` (a `mobile-testing`
plan for it).

### ui-design

**What it is.** Design by writing it: a React 19 + TypeScript + CSS app (Vite 8) on mock data is the design the owner
judges and the reference the developers port to Next.js or Vite, Tauri and React Native. No design tool. **Use it when**
a screen, a flow, a feature's UI or a design system is to be designed or changed. **Say.**
`/swe:ui-design design the order screens for the support team`.

**What happens.** A brief, then the flow written into `design.json` (every screen, every state, the widths, the mock
clock), then one design system first (tokens in TypeScript rendered as CSS custom properties; primitives that own every
HTML element and take props a React Native component can take), the contract and mock data, the screens as pure views
plus reducer hooks, every state in a gallery (`/gallery/<screen>/<state>`) and a clickable prototype on named scenarios
(`/?scenario=<name>`). Then a look in a real browser with agent-browser at every width, and the handoff.

**Rules.** One design per request, iterated with the owner; mock data only (no `fetch`, socket or environment value);
tokens only; screens portable; every state (loading, empty, error, slow, large, realtime) or `none:` with the reason;
the same pixels every run (seeded data, fixed clock, reduced motion); WCAG 2.2 AA with zero lint errors and zero axe
violations; the designer never merges. **References.** `workflow`, `design-system`, `states`, `responsive-a11y`,
`browser-check`. **Files.** `assets/design-app`: the template with two example screens and every state, its unit tests,
Playwright screenshots of every state at desktop, tablet and mobile with the axe audit, the flows, a CI workflow and
`make verify`.

### mock-data

**What it is.** The data of a design or a frontend without an API: the data contract as TypeScript types that match
the future API, seeded fixtures, a mock API and realtime simulators. **Use it when** a design or a prototype needs data
or states, or an API still to be built needs a contract. **Say.** `/swe:mock-data add a live feed of new orders`.

**What happens.** The contract first (the API's names, ids and money as strings, ISO times, cursor pages, a typed error,
live messages with a sequence number); builders on a seeded faker with its clock at the design's `now`; the ready,
edge-case and large sets; a mock API with latency, failures decided at answer time and cancellation; a live feed on
timers that opens, sends, repeats, drops and reopens; one named scenario per state. **Rules.** Never a real API or
real data; deterministic and pinned by a test; totals that add up; screens never import mocks. **References.**
`contract`, `fixtures`, `realtime`.
