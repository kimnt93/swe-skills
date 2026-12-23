# Dev stack

The stack the `swe` skills assume. Each row names the choice and the skill that holds the rules. When a project
differs, its `ARCHITECTURE.md` and its agents file (such as `AGENTS.md`) win; the skills say so where it matters.

## Languages: one job each

| Job | Language | Why | Skill |
|---|---|---|---|
| HTTP APIs and backend services | **Go** with Fiber v3 | one static binary, simple concurrency, fast to build and deploy | `go-code` |
| ML, data, feature pipelines, model serving | **Python 3.11+** | the ML ecosystem; Litestar for services | `py-code` |
| Performance-critical cores | **Rust** (axum; PyO3 + maturin for Python cores) | predictable latency, memory safety | `rust-code` |
| Web apps and dashboards | **TypeScript**: Next.js (App Router) or Vite + React | server-rendered apps, or SPAs for internal tools | `ts-code` |

Router rule: Go unless the task is ML or data (Python) or a measured hot path (Rust). See `swe`.

## Data and messaging

| Concern | Choice | Notes |
|---|---|---|
| Database | **PostgreSQL** | raw SQL by default (go-pg v10, psycopg 3, tokio-postgres); multi-line SQL, bounded lists |
| ORM | **GORM** (Go), **SQLAlchemy 2** (Python) | only when asked or already present (`db-orm`); both run on PostgreSQL, MySQL, SQLite; Rust stays on raw SQL |
| Migrations | **goose** SQL files, run by a one-shot job | `db-migrations`; expand and contract for risky changes |
| Cache | **Redis** (go-redis v9, redis-py, redis-rs) | |
| Streaming | **Kafka** (confluent-kafka-go v2, confluent-kafka, rdkafka) | idempotent consumers (`principles`) |
| Object storage | **S3 API on RustFS** (AWS SDK v2, boto3, aws-sdk-s3) | |
| Dataframes | **polars** (not pandas) | |
| JSON and time | msgspec, orjson, ciso8601 (Python) | no pydantic |

## Data engineering

| Concern | Choice | Skill |
|---|---|---|
| Realtime pipelines | **Pathway**: Kafka in, windows and joins, Kafka or database out | `data-pathway` |
| Batch and scheduled pipelines | **Dagster** assets, partitions, asset checks, schedules | `data-dagster` |
| Pipeline metrics | an OTel contract per framework: `stream_pipeline_*` (Pathway), `dagster_*` (Dagster), each with its timeframes | `data-pathway`, `data-dagster` |
| Dashboards | Grafana JSON checked against the metrics the code emits | `data-pathway`, `data-dagster` |

## Platform

| Concern | Choice | Skill |
|---|---|---|
| Packaging and deploy | **Docker**, **Docker Swarm** stacks, **Traefik** routing by Host rule and labels | `deployment-setup` |
| HTTP contract | `/v1` versions, Swagger at `/docs`, `/healthz`, port 3000, `x-internal-service-token` | `api-contract` |
| CI | **GitHub Actions**; `make verify` is the one required check | `verify-create`, `github` |
| Source control | GitHub, trunk on `main`, rebase merges only, Conventional Commits | `github` |
| Change logs | `CHANGELOG.md` per repo in the PR; `changelog/` in the project directory | `changelog` |

## Observability

| Signal | Choice | Skill |
|---|---|---|
| Logs | structured JSON (zerolog, jlogger, pino, tracing) to **Loki** | `service-logging` |
| Traces | **OpenTelemetry** (OTLP), service graph first | `service-tracing` |
| Metrics | OTel to **Mimir** / Prometheus, **Grafana** (pipeline metrics only for Pathway and Dagster) | `data-pathway`, `data-dagster` |
| Errors | **Sentry** or **GlitchTip** through the DSN, nothing private sent | `service-errors` |

## Quality

| Concern | Choice | Skill |
|---|---|---|
| Formatting and lint | gofmt + goimports + golangci-lint; ruff and PEP 8 (79); rustfmt + clippy `-D warnings`; ESLint | language skills |
| Tests | tests first for bugs; Go `testing`, pytest, `cargo test`, Vitest + Testing Library, Playwright | `tdd` |
| Risky logic: amounts, limits, state changes, retries, duplicates | rules with IDs, checked on the real code: property tests (Hypothesis, `rapid`, `proptest`, fast-check), Lean 4 with shared cases, TLA+ with recorded runs (everystate in every run, TLC for the last word in the full one); one report in the pull request, no merge condition | `logic-proof` |
| Money paths | replay of a recorded day against a golden file, beside the rules above | `replay-test`, `logic-proof` |
| Review | an agent that wrote none of the change reviews; findings are proven by a run | `interrogate` |

## Agents

| Concern | Choice |
|---|---|
| Orca | the one place agents run: workspaces, one git worktree per task, orchestration between bots and workers |
| Orca bots | standing role holders (CTO/CEO, architect, designer, developer, tester, devops, reviewer) that orchestrate and never do the task themselves |
| Harnesses | the coding CLIs Orca runs agents in; the plugin installs into each (`make harness` lists them) |
| Which agent | one agent table per team: harness, model and reasoning effort for `simple`, `medium`, `hard` and `planner/architect`, and where the team wants them `coding` and rows of its own; no default |

Change this file in the same PR as the choice it describes.
