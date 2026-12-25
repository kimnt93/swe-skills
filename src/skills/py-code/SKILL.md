---
name: py-code
description: "Write, change, review or test Python: ML training and evaluation, dataframes, a Litestar service, Postgres, Redis, Kafka, S3, SQL. House stack: uv, msgspec, polars, psycopg (no pydantic, no pandas); tested template."
metadata:
  group: language
  summary: "ML and data in Python: polars, msgspec, and Litestar to serve a model"
  version: "1.0"
---

# Python code

**Python is for ML and data.** A new HTTP API is Go/Fiber (`go-code`); Litestar only serves a Python model or a data
endpoint in process. A measured hot loop moves to Rust through PyO3 (`rust-code`).

## How to work

1. **The project's conventions win.** Read `pyproject.toml`, `AGENTS.md` and one sibling module per layer you touch.
   The defaults here are for new code.
2. **Read the page that matches the request**, and start from the tested files in `assets/template` instead of writing
   an adapter from scratch.
3. **Work inside-out:** domain, application port, adapter, route, composition.
4. **Verify** with the checks at the end. Report what ran and what did not.

| The request | Read |
|---|---|
| a new service or project, its layout and settings | [scaffold](references/scaffold.md) |
| which library | [stack](references/stack.md) |
| ML: features, splits, training, evaluation, serving | [ml](references/ml.md) |
| JSON, timestamps, dataframes, speed | [data](references/data.md), measured with `<this skill>/scripts/bench.py` |
| a Litestar route, schema or error handler | [litestar-api](references/litestar-api.md); the contract behind it (`/v1`, `/docs`, `/healthz`, `/internal`, port 3000): the `api-contract` skill |
| PostgreSQL | [postgres](references/postgres.md); a schema change: `db-migrations`; an ORM, only when asked: `db-orm` |
| Redis, Kafka, S3 or RustFS | [redis](references/redis.md), [kafka](references/kafka.md), [s3](references/s3.md) |
| Celery, a worker or consumer process | [worker](references/worker.md) |
| a feature through all layers | [feature](references/feature.md) |
| tests | [test](references/test.md) |
| a refactor | [refactor](references/refactor.md) |
| **any SQL query**, or code that is hard to read | [readable-code](references/readable-code.md) |
| amounts, limits, rounding, state changes, retries, duplicates, permissions | the [logic-proof](../logic-proof/SKILL.md) skill |
| Rust for speed, PyO3, wheels | [pyrust-scaffold](../rust-code/references/pyrust-scaffold.md), [pyrust-binding](../rust-code/references/pyrust-binding.md), [pyrust-polars](../rust-code/references/pyrust-polars.md), [pyrust-release](../rust-code/references/pyrust-release.md) |
| logs, traces, error reports, Dockerfile, Compose, CI | `service-logging`, `service-tracing`, `service-errors`, `deployment-setup` |
| a pipeline | `data-pathway` (streaming), `data-dagster` (batch) |

## House rules

- **Libraries:** uv, ruff, Litestar + uvicorn, msgspec, psycopg 3, redis-py, confluent-kafka, boto3, Celery, polars, and
  orjson and ciso8601 on hot paths; SQLAlchemy 2 only when asked ([stack](references/stack.md)).
- **No pydantic, ever**, so no FastAPI and no pydantic-settings, **and no pandas** (polars). Ruff `TID251` in the
  template fails both. API models and messages are `msgspec.Struct`s.
- **Layers:** `api -> application -> domain`. Adapters (`db/`, `messaging/`) implement the application's ports. The
  domain does no I/O and reads no clock. The import-linter contracts in the template's `pyproject.toml` fail a breach.
- **Environment only:** the `settings/` package is the one reader of environment variables, one module per
  infrastructure. A secret is a `Secret` read from `NAME` or `NAME_FILE` (a Swarm secret), with **no default**. The
  variable names are in `assets/env/`; copy only the modules the service uses. `.env.example` lists every variable,
  secrets blank.
- **Nothing blocking in `async def`:** async clients, `asyncio.to_thread` for boto3, an executor for the Kafka poll.
- **79 columns**, type hints on public functions, exception names that end in `Error`, UTC-aware datetimes, no per-row
  Python in a data path.
- **SQL is a module-level triple-quoted constant**, one clause and one column per line, values as `%s` parameters.

## Verify

These check a whole project, so they run [once, in CI](../build-slot/SKILL.md#steps). While you code, run the first line for the
files you changed (`uv run pytest tests/test_items_api.py`). In commands, `<this skill>` is the folder of this `SKILL.md`.

```bash
uv run ruff format --check src tests && uv run ruff check src tests && uv run pytest
PYTHONPATH=src uv tool run --from import-linter lint-imports --no-cache     # the layers, as `make verify` checks them
# live adapters, with the deployment-setup templates:
docker compose -f docker-compose.infra.local.yaml up -d && scripts/health.sh --wait postgres,redis,kafka,s3
set -a; . ./.env; set +a; uv run pytest -m integration -o addopts=""
```
