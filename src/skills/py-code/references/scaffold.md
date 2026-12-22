# Python scaffold

Start from `assets/template`: it holds the stack ([stack](stack.md)) and the layers, and its tests pass.

```text
pyproject.toml            uv + hatchling, ruff, import-linter contracts, pytest (integration tests off by default)
schemas/                  goose SQL migrations (never edited once released)
src/service/
  settings/               the only readers of the environment: _base.py (Secret, NAME_FILE), postgres.py redis.py kafka.py
                          s3.py; __init__.py composes Settings
  domain/                 pure rules and value types: no I/O, no framework, no logging, no clock
  application/            use cases + ports (typing.Protocol, declared where used); imports domain only
  db/ messaging/          adapters: psycopg pool (SQL here only), redis-py, boto3, confluent-kafka
  api/                    app.py (factory, lifespan, middleware), routes/, envelope.py, schemas.py, deps.py, versions.py
  observability/          service_logging.py, copied from the service-logging skill: change it there
  cli.py                  `service serve`; add `worker`, `consume` as separate processes
tests/                    unit tests (fakes, TestClient) + test_integration.py (real infrastructure)
```

1. Copy `assets/template/.` into the new repository. Rename the package (`service`) in `pyproject.toml`, the imports
   and `[project.scripts]`, and `SERVICE_NAME` in `.env.example`.
2. Delete the adapters the service does not use, with their lines in `api/app.py`, `settings/` and `.env.example`.
3. Keep the sample `item` as the pattern for the first feature ([feature](feature.md)), or rename it.
4. `uv sync`, `cp .env.example .env`, fill the blank secrets, run the skill's checks.
5. Deployment: `deployment-setup` (Dockerfile.python, Compose, `health.sh`, a one-shot `migrate` job). Traces:
   `service-tracing`.

What the template already does, so keep it: a missing setting fails by name, and a test loads `.env.example`; a domain
failure is a registered handler and everything else a logged, generic 500; on SIGTERM uvicorn waits 15 s, then the
lifespan closes the pool and Redis and drains the producer; `log_config=None` leaves all output to the JSON logger;
the API follows the [api-contract](../../api-contract/SKILL.md) skill (there is no `/readyz`; a second version is
`"v2"` in `api/versions.py`).
