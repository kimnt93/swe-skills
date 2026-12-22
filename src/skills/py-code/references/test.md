# Python tests

Test behaviour at the lowest layer that can show it. Reference: `assets/template/tests`.

## Unit tests (default `pytest`, no infrastructure)

- **Fakes, not mocks.** Ports are small Protocols: a 10-line `FakeRepo` in `conftest.py`. `unittest.mock` only for
  what you do not own.
- **Inject time, ids and randomness** (`now=lambda: ...`, `new_id=lambda: "id-1"`); `freezegun` only where that is
  impossible.
- **API:** `TestClient(create_app(settings, items_service=fakes))`, a table of request, status and error `code`. Also:
  a generic 500 leaks nothing (`raise_server_exceptions=False`), and auth runs before the handler.
- **Settings:** every secret is required by name, `NAME_FILE` is read, a secret never shows in `repr`, `str` or
  `dataclasses.asdict`, `.env.example` loads with dummy secrets and keeps them blank. Clear what the shell may have
  set (`monkeypatch.delenv`).
- **Async:** `asyncio_mode = "auto"`. Never sleep to wait for a result: await the event or queue with a timeout.
- **Data:** tiny inline polars frames and `polars.testing.assert_frame_equal`, with nulls, time zones and determinism.
- **Risky logic has property tests**, one per rule (Hypothesis): the
  [example](../../logic-proof/assets/example/tests/test_payout_rules.py), the
  [polars one](../../logic-proof/assets/properties/polars/tests/test_sales_rules.py), and the
  [logic-proof](../../logic-proof/references/property-tests.md) skill.
- A new safeguard needs a test that fails when it is removed.

## Integration tests (`-m integration`, off by default)

Real PostgreSQL, Redis, Kafka and S3 for SQL, locking, expiry and delivery; `fakeredis` and `moto[s3]` never replace
them there. They skip themselves when the environment is not set. The commands are in the skill's Verify section;
`docker compose -f docker-compose.infra.local.yaml down -v` cleans up.

| Adapter | Assert |
|---|---|
| PostgreSQL | goose Up applies; round trip; a missing row raises `NotFoundError`; the upsert is idempotent; `SKIP LOCKED` claim |
| S3 / RustFS | put, get, list, delete; a missing key raises `ObjectNotFoundError`; bucket health check |
| Redis | a second lock holder is refused; release frees it; the TTL expires |
| Kafka | create and seed the topic first, publish until the consumer receives; key and value intact; commit after the handler |

Use unique names per run (`uuid` topics, keys, groups). CI runs the same checks in the image the Dockerfile builds,
then the integration job on a runner with Docker.
