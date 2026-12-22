# Rust stack

Use these unless the project already has a working different choice. The versions are in the templates' `Cargo.toml`.

*Verified on 2026-12-22 with: the template's format, clippy and unit tests on Rust 1.98, axum 0.8.9, tokio 1.55,
tokio-postgres 0.7, redis 0.27, rdkafka 0.38, aws-sdk-s3 1.166; the PyO3 template on pyo3 0.28, numpy 0.28, Python 3.13.
The live tests last ran on 2026-11-02, against PostgreSQL, Redis, Kafka and RustFS.*

| Concern | Crate | Rule |
|---|---|---|
| toolchain | edition 2021+, `rust-toolchain.toml` (stable, `rustfmt`, `clippy`) | `unsafe_code = "forbid"` in `[workspace.lints]` |
| errors | `thiserror` for library and domain enums, `anyhow` only in binaries | one enum per crate boundary, a stable `code()`, no secret in a message |
| async, HTTP | `tokio`, `axum` 0.8, `tower` | thin handlers, one envelope ([feature](feature.md)) |
| serialisation, time | `serde`, `serde_json`; `time` (not `chrono`) with `serde::rfc3339` | UTC everywhere |
| fast JSON | `sonic-rs` or `simd-json` | only on a measured hot path; `serde_json::value::RawValue` forwards without parsing |
| logs, traces | `tracing` + `tracing-subscriber` (JSON), OpenTelemetry | `service-logging`, `service-tracing`; a span per boundary, fields and not text |
| PostgreSQL | `tokio-postgres` + `deadpool-postgres`, raw SQL; `sqlx` where compile-time checks are wanted | SQL only in the infra crate ([postgres](postgres.md)); no ORM |
| Redis | `redis` with `ConnectionManager` | ([redis](redis.md)) |
| Kafka | `rdkafka` behind a Cargo feature | builds librdkafka, so it needs cmake ([kafka](kafka.md)) |
| S3, RustFS | `aws-sdk-s3` | ([s3](s3.md)) |
| dataframes | `polars`, pinned exactly, `default-features = false` | one version in the workspace: `cargo tree -d -i polars` prints nothing |
| concurrency | `parking_lot`, `arc-swap`, `rayon` for CPU work | no blocking I/O under a lock |
| hashing | `blake3` (digests), `ahash` or `hashbrown` (maps) | |
| Python bindings | `pyo3` (abi3), `pyo3-polars`, `maturin` | [pyrust-scaffold](pyrust-scaffold.md) |
| tests | `#[test]`, `#[tokio::test]`, `#[ignore]` for live infrastructure, `criterion` | ([test](test.md)) |

## What the linters do not decide

- **Deterministic:** no `HashMap` order in output (`BTreeMap`), no clock in logic, UTC `time::OffsetDateTime`.
- **Public items have `///` docs,** and a module's `//!` header states its contract. `pub(crate)` for internals; private
  fields with a constructor that validates.
- **A type that holds a secret has a manual `Debug`:** the derived one prints it.
- **A panic is only for a programmer's error at start-up.**
- **Workspace:** every version in `[workspace.dependencies]`, members say `dep.workspace = true`, a heavy optional
  dependency is behind a feature.
- **Speed:** measure first (`criterion`, `cargo flamegraph`). Then borrow instead of clone, `Vec::with_capacity`,
  `bytes::Bytes` for shared buffers, no allocation or log line per item, `rayon`.
