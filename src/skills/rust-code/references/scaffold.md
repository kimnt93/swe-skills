# Rust scaffold

Start from `assets/template`; it holds the [stack](stack.md) and the layers, and passes its checks.

```text
Cargo.toml              [workspace] members crates/*; versions, lints, profiles
rust-toolchain.toml     stable + rustfmt + clippy
.env.example            every variable the config reads; secrets blank
schemas/                goose SQL migrations, never edited once released
crates/svc-core/        PURE: item (domain), ports (traits), service (use cases), error, config/
crates/svc-infra/       adapters: postgres.rs, redis_lock.rs, s3.rs, kafka.rs (feature "kafka"); tests/live.rs (#[ignore])
crates/svc-api/         axum binary: app.rs (router, auth), envelope.rs, docs.rs, health.rs, main.rs (composition + shutdown)
```

1. Copy `assets/template/.`; rename the `svc-*` crates and the sample `item`; `cp .env.example .env` and fill the blank
   secrets.
2. Delete the adapters and config modules you do not use, with their lines in `config/mod.rs`. Kafka is behind
   `--features kafka` because it needs cmake, in CI and in the image's build stage.
3. Run the skill's checks.
4. Deployment: `deployment-setup` (Dockerfile.rust, Compose, `health.sh`). Traces: `service-tracing`.

What the template already does, so keep it: one start-up error lists every configuration problem by name; the envelope
always carries every field; an infrastructure error is logged and never returned; a handler has `#[utoipa::path]` and is
listed in `ApiDoc`; SIGTERM ends in a graceful shutdown and a producer `flush()`; the API follows the
[api-contract](../../api-contract/SKILL.md) skill (`/healthz` at the root, outside the auth layer; no `/readyz`).
