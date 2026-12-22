---
name: service-tracing
description: "Add, fix or check OpenTelemetry traces in Go, Python, TypeScript or Rust: who calls whom, a service missing from the graph, broken trace ids over HTTP, Kafka or SQL. Templates, env contract, a local verifier."
compatibility: Templates tested with Go 1.26 / otel-go 1.48, Python 3.14 / opentelemetry-sdk 1.46, Node 26 / sdk-trace-node 2.12, Rust / opentelemetry 0.33. The scripts need python3 only (the scanner reads Compose files with PyYAML when installed).
metadata:
  group: observability
  summary: "OpenTelemetry tracing: service dependencies by default, span detail on request"
  version: "2.0"
---

# Service tracing

Show how services depend on each other; go deeper only when asked.

| Mode | When | Result |
|---|---|---|
| **Dependency**, the default | "add tracing", "trace this service", "show the service graph" | one name per service, a span at every call between services, queues and datastores, context passed on, a verified map |
| **Detailed** | the user asks for spans of business operations, latency inside the service, attributes, links, log correlation, tuned sampling | the same **plus** internal spans |

Start in dependency mode and say so. Change only on request, or when the goal needs it (say why). Add no internal or
per-item span "for completeness": with `TRACING_DETAIL=false`, the default, `detail_span()` does nothing.

## Steps

In commands, `<this skill>` is the folder of this `SKILL.md`.

1. **Read the service:** start and stop, HTTP and gRPC servers and clients, queues, datastore clients, Compose files,
   existing telemetry. Keep an existing provider, logger and instrumentation. An SDK set up for metrics is not tracing.
2. **Map the calls:** `python3 <this skill>/scripts/find_dependencies.py <repo> [<repo>...]` lists services,
   infrastructure, routes, client libraries and **gaps**, with credentials removed. Confirm each row in the code and keep
   the map in the project's docs ([dependency-map](references/dependency-map.md)).
3. **Name each service and set the variables** ([env](references/env.md), `assets/tracing.env.example`).
   `OTEL_SERVICE_NAME` is the same as `SERVICE_NAME` and the Compose service. The token is a mounted secret without a
   default.
4. **Copy the template,** make one tracing object at the entry point and shut it down at the end:

   | Language | Template in `assets/templates/` | Read |
   |---|---|---|
   | Go | `go/tracing.go` | [go](references/go.md) |
   | Python | `python/service_tracing.py` | [python](references/python.md) |
   | TypeScript, JavaScript | `typescript/serviceTracing.ts` | [typescript](references/typescript.md) |
   | Rust | `rust/service_tracing.rs` | [rust](references/rust.md) |

   All four have `server_span`, `client_span`, `peer_span`, `producer_span`, `consumer_span`, `detail_span`,
   `inject`/`ids` and `shutdown`. A missing or bad context starts a new trace.
5. **Put spans on the boundaries only.** Use the framework's or driver's instrumentation that the language's page names,
   and the helpers where there is none. Every hop passes the context on
   ([spans and export](references/spans-and-export.md)). A datastore, broker or third party without instrumentation gets
   `peer_span`, or the graph loses the edge.
6. **Keep it cheap:** on a busy feed no span per message (pass the headers, sample), sampling follows the parent, export
   runs beside the request.
7. **Deployment:** variables, secret and network of the collector are in the `deployment-setup` templates.
8. **Verify** ([verification](references/verification.md)): start the receiver, send one request through the services,
   and require every edge of the map. Then set each row to `verified` or `gap`.

   ```bash
   python3 <this skill>/scripts/otlp_trace_check.py --map docs/dependency-map.md
   ```

**Detailed mode** adds spans for the important work, links, safe attributes, a sampling policy and log correlation
([spans and export](references/spans-and-export.md)). Set `TRACING_DETAIL=true` for that service and environment, and
verify with `--mode detailed`.

## Rules

- **One `service.name` per deployable:** two services with one name become one node that calls itself.
- **One provider per process,** made at the entry point, in each worker after a fork. Never a second provider, logger or
  context manager.
- **No secret, payload, SQL text or value with many variants** in a span's name, attributes or status.
- **Tracing never stops the service:** a missing collector fails no request; an empty endpoint turns the export off.
- **Only received spans and seen edges prove tracing,** not a started SDK or an exported metric.
- **Readable code:** the templates have the layout of [Go](../go-code/references/readable-code.md),
  [Python](../py-code/references/readable-code.md) and [Rust](../rust-code/references/readable-code.md), and Prettier's
  in TypeScript; code you add to them has it too.
