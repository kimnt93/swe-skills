# Rust + Kafka (rdkafka)

Adapter: `assets/template/crates/svc-infra/src/kafka.rs` (Cargo feature `kafka`); settings: [env-config](env-config.md).
The build needs cmake (`apt-get install cmake` in the build stage).

- `Producer`: `enable.idempotence=true`, `acks=all`, `lz4`. `send(...).await` returns only after the broker's delivery
  report. `flush()` on shutdown.
- `Consumer_`: `enable.auto.commit=false`, `commit` only after the handler succeeded, so handlers are idempotent.
- **Create the topic first:** one created after the subscription is noticed only at the next metadata refresh.
- `Kafka::client_config()` adds the SASL settings only for `SASL_*` protocols.
