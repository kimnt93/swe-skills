# Python stack

Use these unless the project already has a working different choice, and never two libraries for one concern in one
service. The ranges are in the template's `pyproject.toml`; the project's `uv.lock` decides.

*Verified on 2026-12-22 with: the template's unit tests on Python 3.12, Litestar 2.25, msgspec 0.23, psycopg 3.3, redis-py
8.2, ruff 0.17, pytest 9. The live tests last ran on 2026-11-02, against PostgreSQL 17, Redis 8, Kafka 4.1 and RustFS.*

| Concern | Choice | Rule |
|---|---|---|
| interpreter | Python 3.12 or 3.13 | `requires-python = ">=3.12,<3.14"` |
| packaging | `uv` + `hatchling` | `uv.lock` committed; `uv sync --locked` in CI and images |
| style | `ruff format` + `ruff check` | 79 columns; the rule set is in the template's `pyproject.toml`; no black, isort or flake8 |
| API | `litestar` + `uvicorn[standard]` | thin routes, one envelope ([litestar-api](litestar-api.md)) |
| API models, messages, input | `msgspec` (`Struct`, `Meta`, `convert`) | never pydantic |
| settings | a keyword-only dataclass read from the environment | `settings/_base.py` in the template; secrets are its `Secret` type |
| JSON without a schema | `orjson` | with a schema: `msgspec` ([data](data.md)) |
| timestamps | `ciso8601` in hot loops, else `datetime.fromisoformat` | UTC everywhere; never `strptime` per row |
| dataframes | `polars` (lazy), `pyarrow` for interchange, `numpy` | never pandas |
| PostgreSQL | `psycopg[binary,pool]` 3, plain parameterised SQL | no ORM unless asked or already there: SQLAlchemy 2 (`db-orm`) |
| migrations | `goose` SQL files in `schemas/`, a one-shot job | a released file is never edited (`db-migrations`) |
| Redis | `redis`, the asyncio client | locks, caches, wake-ups ([redis](redis.md)) |
| Kafka | `confluent-kafka` | idempotent producer, manual-commit consumer ([kafka](kafka.md)) |
| ClickHouse | `clickhouse-driver` (native) or `clickhouse-connect` (HTTP) | batch inserts |
| S3, RustFS | `boto3` (`aioboto3` if async) | path-style, checksums only when required ([s3](s3.md)) |
| background jobs | `celery[redis]` | tasks carry ids and `traceparent`, not payloads ([worker](worker.md)) |
| HTTP client | `httpx` | always a timeout |
| logs | `jlogger` (`service-logging`) | comes from git through `[tool.uv.sources]`, pinned to a commit; the package of that name on PyPI is another project, so never install it by name alone |
| stateful streams | `pathway`, pinned, where the project already uses it | `data-pathway` |
| traces, metrics | OpenTelemetry (`service-tracing`) | |
| tests | `pytest`, `pytest-asyncio`, `TestClient`, `fakeredis`, `moto[s3]`, `freezegun` | real infrastructure under `-m integration` ([test](test.md)) |

The standard library comes first. A new dependency needs a reason, a maintained project, and a port in front of it
when it does I/O.
