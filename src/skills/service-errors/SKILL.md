---
name: service-errors
description: "Report a service's errors and panics to Sentry or GlitchTip (SENTRY_DSN) from Go, Python, Rust or a web app, with nothing private in the event. Templates, a static audit and a local receiver."
compatibility: Templates tested with Go 1.26 / sentry-go 0.50, Python 3.12 / sentry-sdk 2.72, Rust 1.99 / sentry 0.49. The scripts need python3 only.
metadata:
  group: observability
  summary: "Unexpected errors to Sentry or GlitchTip, with nothing private leaving"
  version: "1.0"
---

# Service errors (Sentry and GlitchTip)

Send unexpected errors to Sentry or the platform's GlitchTip (same protocol) without leaking data. The service logs a
failure once; the SDK turns that line into one grouped event. Traces stay with
[service-tracing](../service-tracing/SKILL.md), logs with [service-logging](../service-logging/SKILL.md).

## The contract

| # | Rule | Concretely |
|---|---|---|
| 1 | **The DSN is the only switch** | `SENTRY_DSN`, or the file that `SENTRY_DSN_FILE` names (Swarm secret). Empty: nothing is sent and nothing fails. Invalid: the start fails **without printing it**. |
| 2 | **An error log line is the event** | Only `error` and `fatal`; never warnings, request summaries or expected faults. One event per message, minute and process; the local log keeps every line. |
| 3 | **Every event is identified** | `environment` is `ENV_NAME`, `release` is `<service_name>@<SERVICE_VERSION>`, the server is `NODE_NAME`; tags `service_name` and, inside a span, `trace_id` and `span_id`. |
| 4 | **Nothing private leaves** | No request, user, cookies, breadcrumbs, contexts, extra data, local variables, log fields, attachments, exception text or panic value. |
| 5 | **Panics are caught at the boundary** | The HTTP recovery reports a fixed message and the stack, never the panic's value. |
| 6 | **Nothing else is switched on** | No SDK tracing or automatic integrations. A Sentry that is down delays no request: a bounded queue, and a flush of 2 to 5 seconds at the end. |

Why, with projects, variables and deployment: [contract](references/contract.md).

## Steps

In commands, `<this skill>` is the folder of this `SKILL.md`.

1. **Read the service** (logger, start and stop, configuration, Compose files, existing Sentry code) and run
   `python3 <this skill>/scripts/audit_errors.py path/to/service`. A service that has Sentry keeps its project and DSN;
   bring it to the contract.
2. **Copy the template** and follow its page:

   | Language | Template in `assets/templates/` | Read |
   |---|---|---|
   | Go (zerolog, Fiber) | `go/errtracking.go`, `go/errtracking_test.go` | [go](references/go.md) |
   | Python (`logging` and the service's logger) | `python/errors.py`, `python/test_errors.py` | [python](references/python.md) |
   | Rust (`tracing`) | `rust/errtracking.rs`, `rust/Cargo.toml.snippet` | [rust](references/rust.md) |
   | Next.js, Vite + React | none: the browser SDK | [frontend](references/frontend.md) |

3. **Add the variable** to the env example (`assets/sentry.env.example`) and the deployment (`assets/compose.sentry.yaml`,
   [contract](references/contract.md#deployment)).
4. **Report once, where the failure is handled:** `log.Error()...Msg("static message")`. The message groups the events,
   so it is a constant sentence.
5. **Verify** ([verification](references/verification.md)): the template's unit tests, then the service against the local
   receiver with `SENTRY_DSN=http://test-key@127.0.0.1:9100/1`: cause one failure, stop the service, and

   ```bash
   python3 <this skill>/scripts/sentry_receiver.py check events.jsonl --environment stg --service <name>
   ```

6. **Report** what you verified and what not. The real project is a check of its own.

## Rules

- **Never log or return the DSN:** it holds the key. The error says "SENTRY_DSN is invalid" and no more.
- **No user id, email, token, SQL, body or exception text in the message.** They go into a log *field*, which stays
  local. The scrubber is the last guard, not the plan.
- **Do not switch on** `send_default_pii`, local variables, breadcrumbs or Sentry's tracing "to see more": open the
  local log by its `trace_id`.
- **Readable code:** the templates have the layout of [Go](../go-code/references/readable-code.md),
  [Python](../py-code/references/readable-code.md) and [Rust](../rust-code/references/readable-code.md); code you add to
  them has it too.
