# Rust feature

Read the neighbouring module in each crate first, and write what reads like it.

1. **Contract:** inputs, outputs, error cases, duplicates, several replicas and tasks at once, money and time units. An
   external rule is named in a comment.
2. **Domain** (`svc-core`): the rule as pure code with a typed error variant (stable `code()`) and tests beside it. No
   I/O crate; the time is a parameter (`OffsetDateTime`).
3. **Port and use case:** a small `trait` in core (`async fn` in trait; a generic use case `Items<R, E>`, no boxing).
   Flow and validation here. Tests use hand-written fakes.
4. **Adapter** (`svc-infra`): the trait with raw SQL or SDK calls. A driver error becomes the core error and its text
   goes no further. A schema change is a new goose file. Writes are idempotent (`ON CONFLICT`).
5. **API** (`svc-api`): extract, call one use case, answer through the envelope (`Result<Response, ApiError>`). The new
   variant gets a status and a stable code in `ApiError::into_response`. Authenticate (constant-time compare) before you
   trust an identity header.
6. **Compose** in `main.rs` only. A new setting goes through the `Loader` ([env-config](env-config.md)) and into
   `.env.example`.
7. **Tests** ([test](test.md)): `#[ignore]` live tests for SQL, locks and Kafka.
8. **Logs:** `tracing` fields (`code`, ids), never a secret or payload; a span for a new outbound call
   (`service-tracing`).

- **Never hold a `std::sync::Mutex` or `parking_lot` guard across `.await`.** No blocking call in async code:
  `spawn_blocking` or a thread of its own. A spawned task has an owner and a way to stop.
- APIs borrow (`&str`, slices). Errors cross a crate's edge with `?` and `From`.
