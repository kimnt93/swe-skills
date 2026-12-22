# Go + Kafka (confluent-kafka-go v2)

Reference: `assets/template/internal/infrastructure/kafkax/kafka.go`. Variables: `assets/env/kafka.env.example`, read by
`config.LoadKafka`; `SASL_*` without a user name and password fails by name.

## Producer

- `"enable.idempotence": true, "acks": "all", "linger.ms": 5, "compression.type": "lz4"`.
- **`Produce` only queues.** On a request path wait for the delivery report (`Produce(msg, deliveryChan)`, as `Publish`
  does). For throughput read `p.Events()` in one goroutine, count successes and failures, and **stop taking input when
  the broker stays away** instead of buffering for ever.
- **Shutdown:** stop the input, `Flush(timeoutMs)`, `Close()`.
- **The key decides the order:** the same key goes to the same partition. A `nil` key spreads the load and keeps no
  order. Say which you use.
- **Forward raw `[]byte` unchanged.** What describes it goes in headers (`source`, `origin=topic:partition:offset`,
  `traceparent`).
- Topic names follow the project's convention (such as `{RUN_ENV}.{service}.{stage}`).

## Consumer

- `enable.auto.commit=false`: commit **after** the handler succeeds (`CommitMessage`). A crash delivers again, so
  handlers are idempotent (deterministic ids, `ON CONFLICT`).
- `auto.offset.reset` is `latest` for a live-only consumer and `earliest` for one that can replay. State which.
- One group per logical consumer (`KAFKA_CONSUMER_GROUP`, with the plane in its name). Scale by partitions, not threads.
- **Create the topic first**, with its partition count: a subscription to a missing topic is not noticed until the next
  metadata refresh (5 minutes by default), and a pipeline that read the partitions once is restarted after an increase.
- Loop on `ReadMessage(timeout)` with `ErrTimedOut` as idle, stop on `ctx.Done()`, and `defer Close()`: without it the
  next consumer waits about 45 s for the session to time out.
- A poison message goes to `<topic>.dlq` after N attempts, with the error type and origin in headers; then commit and
  raise an alert through a metric.

## Operations

- Build with `CGO_ENABLED=1`; the image needs `libstdc++6` and `ca-certificates` (the Go Dockerfile of
  `deployment-setup`). Only where a pure Go build is a hard requirement: `segmentio/kafka-go`.
- A fresh single-node broker needs seconds: gate with `scripts/health.sh --wait kafka`, in integration tests too.
- Metrics: received, dropped and published messages and the lag, with `service_name` as the only identity (no label per
  topic). Spans carry their context in the message headers (`service-tracing`).
- Tests: handlers take plain `*kafka.Message` values. A round trip needs a real broker ([test](test.md)).
