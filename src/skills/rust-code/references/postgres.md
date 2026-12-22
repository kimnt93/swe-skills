# Rust + PostgreSQL (tokio-postgres, raw SQL)

Adapter: `assets/template/crates/svc-infra/src/postgres.rs`; settings: [env-config](env-config.md).

- **Raw SQL in the infra crate only,** laid out as [readable-code](readable-code.md) says.
- `deadpool_postgres::Pool` with `RecyclingMethod::Fast`. Outside local development `NoTls` becomes
  `tokio-postgres-rustls`.
- **Rows become domain types at the edge** (`time::OffsetDateTime` through `with-time-0_3`, UTC). `query_opt` without a
  row is `Error::NotFound`.
- **One transaction per business operation** (`client.transaction()`), idempotent writes (`ON CONFLICT ... DO UPDATE`),
  a `LIMIT` on every list.
- **Driver text never leaves:** `Error::Storage("database operation failed")`, and the cause is logged where it is
  handled.
- `ping()` is the `postgres` check of `/healthz`.
- A schema change is a goose file in `schemas/`, applied by a one-shot job: the `db-migrations` skill. There is no ORM
  for Rust here.
