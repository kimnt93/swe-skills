# Python + Kafka (confluent-kafka)

Reference: `assets/template/src/service/messaging/kafka.py`. Variables: `assets/env/kafka.env.example`, read by
`KafkaSettings` in `assets/template/src/service/settings/kafka.py`; `SASL_*` without a user name and password fails by
name, and `kafka_client_config()` builds the librdkafka dict.

## Producer

- `Producer({**settings.kafka_client_config(), "enable.idempotence": True, "acks": "all", "linger.ms": 5,
  "compression.type": "lz4"})`.
- confluent-kafka is **synchronous**: poll on a background thread and resolve an `asyncio.Future` from the delivery
  callback (`call_soon_threadsafe`), so that `await publish(...)` returns only when the broker acknowledged. Never
  call `produce` and ignore delivery.
- Shutdown: `flush(timeout)`, then stop the poll thread. The key decides the order; say which key you use.
- Your own events: `msgspec.json.encode(Struct)`. `traceparent` and `origin` go in headers, not in the payload.
- Topic names follow the project's convention (such as `{RUN_ENV}.{service}.{stage}`).

## Consumer

- `enable.auto.commit=False`: commit **after** the handler succeeds. A crash delivers again, so handlers are
  idempotent (`ON CONFLICT`).
- `consumer.poll` blocks: run it in an executor, stop on an `asyncio.Event`, and `consumer.close()` in `finally`.
- Decode with a reused `msgspec.json.Decoder(Type)`.
- **Create the topic first**, with its partition count: a subscription to a missing topic is not noticed until the
  next metadata refresh (5 minutes by default).
- A poison message goes to `<topic>.dlq` after N attempts, with the error type and origin in headers; then commit and
  raise an alert through a metric.
- One group per logical consumer (`KAFKA_CONSUMER_GROUP`, with the plane in its name). Scale by partitions.

A fresh single-node broker needs seconds: gate with `scripts/health.sh --wait kafka`, in integration tests too. The
wheel bundles librdkafka, so a glibc image needs no system package.
