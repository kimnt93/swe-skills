---
name: service-logging
description: "Set up, fix or check a service's logs in Go, Python, TypeScript or Rust: one JSON format for Loki with level, service, caller and trace ids. Templates, a line checker, and moving an old logger to the format."
compatibility: The checker script needs python3 only. Templates tested with Go 1.26 / zerolog 1.35, Python 3.14 / jlogger 0.1, Node 26 / pino 10, Rust 1.99 / tracing 0.1.
metadata:
  group: observability
  summary: "One JSON log format in Go, Python, TypeScript and Rust, checked by logcheck"
  version: "1.0"
---

# Service logging

Every service writes one JSON format, so one Loki pipeline and one set of queries read all of them. The format is fixed:
you wire the template into the service and prove the output with the checker.

```json
{"level":"info","development_environment":"local","service_name":"feed-ws","node_name":"docker-host-1","logger":"root","messages_received":361234,"channel_depth":0,"time":"2026-10-07T02:49:55.245633769Z","caller":"feed-data/cmd/feed-data/main.go:171","message":"message statistics"}
```

These eight fields are on every line: `level`, `development_environment`, `service_name`, `node_name`, `logger`, `time`,
`caller`, `message`. Inside a span add `trace_id` and `span_id` together. Your own fields are flat snake_case scalars.
The whole format: [log-format](references/log-format.md).

## Steps

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

1. **Copy the template** of the language and read its page. An existing logger: replace its setup, keep its call sites
   ([migration](references/migration.md)). Add no second logging library.

   | Language | Library | Template in `assets/templates/` | Read |
   |---|---|---|---|
   | Go | zerolog | `go/logger.go` | [go](references/go.md) |
   | Python | kimnt93/jlogger | `python/service_logging.py` | [python](references/python.md) |
   | TypeScript, JavaScript | pino | `typescript/serviceLogging.ts` | [typescript](references/typescript.md) |
   | Rust | tracing | `rust/service_logging.rs` | [rust](references/rust.md) |

2. **Set the variables** (`assets/logging.env.example`). `SERVICE_NAME` is required and is the same value as the
   OpenTelemetry `service.name`. The environment's name is read in the
   [one order](../api-contract/references/contract.md#env-name). `NODE_NAME` is the Docker **host**: in Swarm
   `"{{.Node.Hostname}}"`; other runtimes are in [log-format](references/log-format.md#node_name-is-the-docker-host).
   `LOG_LEVEL` is `info` by default.
3. **Call the setup once, first thing in the process** (`ConfigureFromEnv`, `configure_from_env`, `configureFromEnv`,
   `init_from_env`). A service logs to **stdout**; a library or a CLI that prints results logs to stderr. Replace
   `print`, `console.log` and `fmt.Println` used for diagnosis: plain text in the stream breaks the collector.
4. **Write the log lines** by the rules below.
5. **Verify.** Run the service, or the template's smoke test, and read every FAIL:

   ```bash
   <service> 2>&1 | python3 <this skill>/scripts/logcheck.py --service <SERVICE_NAME> --env <env> --node <node> --require-trace
   ```

   `--require-trace` only when the code runs inside spans. Exit code 0: every line conforms. Add a unit test that
   captures one line and asserts the required fields.
6. **Loki:** only `development_environment`, `service_name` and `node_name` become labels.

## Rules

- **Never log** credentials, tokens, DSNs, SQL text, message payloads or personal data. Name the variable instead.
- **Levels:** `info` for start, stop and a periodic statistics line; `warn` for what recovers; `error` for a failure
  somebody must know; `fatal` only just before the exit; `debug` for internals.
- **Once per operation, never per message in a hot path:** counters belong in metrics.
- **Errors:** `error` is the message, `error_type` the class, `stack` only for an unexpected exception.
- **Pass the context,** so the trace ids are attached: Go needs `.Ctx(ctx)` on the event, the others find the span. No
  span, no ids: never an empty string.
- **`time` has exactly 9 fractional digits.** Go's `RFC3339Nano` cuts zeros, so the template has a fixed layout.
- **`caller` is relative** and starts with the project's folder. Build Go with `-trimpath`.
- **jlogger alone is not enough:** no time zone, no `caller`, and `warning` and `critical` as levels. The template fixes
  all three.
- **Your own field with a core name** (`time`, `level`) comes out as `field_<name>`.
- **Readable code:** the templates have the layout of [Go](../go-code/references/readable-code.md),
  [Python](../py-code/references/readable-code.md) and [Rust](../rust-code/references/readable-code.md), and Prettier's
  in TypeScript; code you add to them has it too.
