# Rust tests

Reference: `assets/template` (`#[cfg(test)]` modules, `crates/svc-api/src/tests.rs`, `crates/svc-infra/tests/live.rs`).

## Unit tests

- A test module says `#[allow(clippy::unwrap_used, clippy::expect_used)]`.
- **Table-driven:** an array of `struct Case { name, ... }` and a loop with the case's name in every assertion message.
- **Risky logic has property tests**, one per rule (`proptest`): the [Rust
  example](../../logic-proof/assets/properties/rust/tests/payout_rules.rs) of the
  [logic-proof](../../logic-proof/references/property-tests.md) skill.
- **Fakes, not mock crates:** a port is a small trait, implemented in the test (`FakeRepo(Mutex<HashMap<..>>)`).
- **Inject time and ids** (`fn() -> OffsetDateTime`, `fn() -> String`).
- **Settings:** every secret is required by name, one error lists every problem and no value, `Debug` hides secrets,
  `NAME_FILE` is read, and `env_example_is_complete` loads `.env.example` with its secrets blank.
- **Handlers:** `router().oneshot(Request)` (`tower::ServiceExt`): status, `error.code`, and every envelope field present.
- **Async:** wait on a channel or future with `tokio::time::timeout`, never `sleep` for a result.

## Live tests (`#[ignore]`)

Real PostgreSQL, Redis, Kafka and RustFS, ignored so that a plain `cargo test` needs nothing. The commands are in the
skill's Verify section; `docker compose -f docker-compose.infra.local.yaml down -v` cleans up.

| Adapter | Assert |
|---|---|
| PostgreSQL | goose Up applies; round trip; an unknown or invalid id is `NotFound`; the upsert is idempotent; timestamps are UTC |
| Redis | a second lock holder is refused; only the owner releases; release frees it |
| Kafka | create the topic first, publish with a header, consume, commit only after the handler |
| S3 / RustFS | put, get, list, delete; a missing key is `NotFound` |

Use unique names per run (`Uuid` keys, topics, groups), and `--test-threads=1` when tests share one database. CI runs
the skill's checks and `cargo deny check` where it is configured, then the live job on a runner with Docker, with cmake
installed when Kafka is built.
