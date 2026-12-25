# Python refactor

Behaviour does not change. Each step passes the tests and could be committed alone.

1. **Pin the behaviour.** Run the tests of the modules you will touch (`uv run pytest tests/test_items_api.py`). No test
   around the code: write one of what it does today, errors and edge cases included, before you touch it
   ([test](test.md)).
2. **One smell, one commit**, never mixed with a bug fix or a library swap. An old import path stays as a re-export
   only until the last caller has moved.
3. **After each step** run the tests of the modules you touched, ruff and the greps below.

| Found | Move it to |
|---|---|
| SQL, rules or formatting in a route | route -> use case -> port; the rule into `domain`, the SQL into `db/` |
| a driver or `litestar` imported in domain or application | a `Protocol` in `application/ports.py`, the adapter in `db/` or `messaging/`, wired in the lifespan |
| clients at module level, `os.environ` in many places | the `settings/` package; adapters take settings or a client in the constructor |
| `datetime.now()`, `uuid4()`, `random` in logic | injected `now` and `new_id` |
| a blocking call in `async def` | an async client, `litestar.concurrency.sync_to_thread`, or a plain `def` route with `sync_to_thread=True` |
| pandas, `iterrows`, `json` or `dateutil` per message | polars expressions, a `msgspec` decoder ([data](data.md)) |
| `dict[str, Any]` between layers | a `msgspec.Struct` or a frozen dataclass |
| `except Exception: pass`, an error recognised by its text | a typed exception, handled by name, its cause logged once |
| a module over about 400 lines, a `utils.py` | small modules, each named for its noun |

```bash
! grep -rEn "^(from|import) (psycopg|redis|confluent_kafka|litestar)" src/*/domain src/*/application
! grep -rEni "pydantic|fastapi" src pyproject.toml
! grep -rEn "^(from|import) .*(\.db|\.messaging|\.api)" src/*/domain src/*/application
```

A refactor that needs a public API change, a schema change or a released migration is no refactor any more: stop and
say so. Delete no data.
