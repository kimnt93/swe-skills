---
name: rust-code
description: "Write, change, review or test Rust: a hot path, an axum service, Postgres, Redis, Kafka, S3, or a Rust core for a Python package (PyO3, maturin wheels, numpy, polars). House crates, layout, tested templates."
metadata:
  group: language
  summary: "Performance: hot paths, Rust cores for Python via PyO3, low-latency services"
  version: "1.0"
---

# Rust code

**Rust is for performance:** a hot path that Go or Python cannot make fast enough (tight loops, numeric kernels,
parsers, large in-memory work), a Rust core for a Python package (PyO3), a low-latency service. Bring the number that
justifies it (the **explain-the-number** principle). An ordinary new API is Go (`go-code`).

## How to work

1. **The project's conventions win.** Read `Cargo.toml` (features, pinned versions), `AGENTS.md` and one sibling module
   per crate you touch. The defaults here are for new code.
2. **Read the page that matches the request**, and start from the tested files in `assets/template` (service) or
   `assets/pyrust-template` (Python package).
3. **Work inside-out:** core types and ports, adapter, API or binding, composition.
4. **Verify** with the checks at the end. Report what ran and what did not.

| The request | Read |
|---|---|
| a new workspace, crate or axum service | [scaffold](references/scaffold.md) |
| which crate, workspace rules, speed | [stack](references/stack.md) |
| settings, secrets, `.env.example` | [env-config](references/env-config.md) |
| PostgreSQL | [postgres](references/postgres.md); a schema change: `db-migrations` |
| Redis, Kafka, S3 or RustFS | [redis](references/redis.md), [kafka](references/kafka.md), [s3](references/s3.md) |
| a feature or endpoint through all layers | [feature](references/feature.md); the contract behind an API (`/v1`, `/docs`, `/healthz`, `/internal`, port 3000): the `api-contract` skill |
| tests | [test](references/test.md) |
| **any SQL query**, or code that is hard to read | [readable-code](references/readable-code.md) |
| a Python package with a Rust core | [pyrust-scaffold](references/pyrust-scaffold.md) |
| a Rust function or class for Python: numpy, GIL, exceptions, stubs | [pyrust-binding](references/pyrust-binding.md) |
| a polars frame in or out of Rust | [pyrust-polars](references/pyrust-polars.md) |
| wheels, CI matrix, publishing | [pyrust-release](references/pyrust-release.md) |
| amounts, limits, rounding, state changes, retries, duplicates, permissions | the [logic-proof](../logic-proof/SKILL.md) skill |
| logs, traces, error reports, Dockerfile, Compose, CI | `service-logging`, `service-tracing`, `service-errors`, `deployment-setup` |

## House rules

- **Crates:** tokio, axum, serde, thiserror, tracing, `time`, tokio-postgres + deadpool with raw SQL (no ORM), redis,
  rdkafka, aws-sdk-s3, polars (pinned), pyo3 (abi3) + maturin ([stack](references/stack.md)).
- **Layers:** `core` (pure: domain, ports, use cases, config), `infra` (adapters), `api` (axum binary). Core does no I/O
  and reads no clock.
- **In a Python package Rust owns the logic:** the core crate holds the one implementation, the pyo3 crate converts
  types and errors and releases the GIL (`py.detach`). `pyo3`, `numpy`, `pyo3-polars` and `polars` move as one set.
- **Environment only:** the `config` module is the one reader of environment variables. A secret is read from `NAME` or
  `NAME_FILE` (a Swarm secret), with **no default**; `Debug` hides it; `.env.example` lists every variable, secrets
  blank.
- **No `unwrap()` or `expect()` on external input,** no `unsafe`, typed errors with stable codes and no secret in a
  message.
- At most two operands in a condition. **SQL is a named multi-line `const`,** one clause and one column per line, values
  as `$1`.

## Verify

The first line is for while you code. The others check a whole project, so they run [once, in CI](../build-slot/SKILL.md#steps).

```bash
cargo clippy -p svc-core --all-targets -- -D warnings && cargo test -p svc-core --lib item::     # a binary: --bins, tests/live.rs: --test live
cargo fmt --all -- --check && cargo clippy --workspace --all-targets --all-features -- -D warnings && cargo test --workspace
docker compose -f docker-compose.infra.local.yaml up -d && scripts/health.sh --wait postgres,redis,kafka,s3          # deployment-setup templates
set -a; . ./.env; set +a; cargo test -p svc-infra --features kafka -- --ignored --test-threads=1                    # live adapters
maturin develop --release && pytest -q && ruff format --check python tests && ruff check python tests               # Python extension
```
