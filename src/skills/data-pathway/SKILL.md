---
name: data-pathway
description: "Build, change or debug a realtime pipeline in Pathway (Python): Kafka in and out, windows, joins, late data, state, lag and latency. Project template, metric contract and Grafana dashboard."
compatibility: Python 3.11+ and the pathway package (Linux or macOS). The template's pure-logic tests run with pytest alone; its Pathway tests need pathway and pandas installed. All of them pass with pathway 0.35 (2026-12-22); the job was not run against a live Kafka.
metadata:
  group: data
  summary: "Realtime Pathway pipelines: Kafka in/out, windows, template, OTel metrics, dashboard"
  version: "1.0"
---

# Pathway pipelines

Pathway runs a streaming dataflow written as Python table operations and keeps every output up to date as rows arrive.
It is for **transforms, windows and joins over Kafka** whose result must update continuously.

| The need | Use |
|---|---|
| a Kafka topic in, a cleaned, enriched or aggregated topic out, continuously | **Pathway** |
| a window per key, the latest value per key, a streaming join | **Pathway** |
| a stateless consumer that calls an API or writes rows | `go-code` |
| an hourly or daily batch, backfills, lineage | `data-dagster` |
| model training and evaluation | `py-code` |

## How to work

1. **Write the contract before code:** topics and schemas, units, the window and its event-time column, the lateness you
   accept.
2. **Copy the template** `assets/template/` and rename the package and the service.
3. **Keep the logic pure** in `transform.py`, without a `pathway` import, and wire it in `pipeline.py`
   ([pipeline](references/pipeline.md)). The functions get ordinary tests, `build` gets static-table tests.
4. **Metrics:** call the template's `pipeline_metrics.py` as [metrics](references/metrics.md) says, and import
   `assets/grafana-dashboard.json`.
5. **Deploy** one replica per consumer group with a volume for its state ([deploy](references/deploy.md),
   `deployment-setup`).
6. **Verify**, then run it against a local Kafka: produce the sample messages and read both output topics. The template
   itself was never run against a live Kafka, so this run is yours. Report what ran.

| About | Read |
|---|---|
| the exported metrics: names, statuses, how each is computed | [metric-contract](references/metric-contract.md) |
| a window, the commit interval, latency, an alert's query | [timeframes](references/timeframes.md) |
| rules that must hold for every order of rows: a repeated or late row, a restart, amounts | the [logic-proof](../logic-proof/SKILL.md) skill, from its [polars example](../logic-proof/assets/properties/polars/tests/test_sales_rules.py) |

## Settings, logs, traces and errors

`pipeline/settings/` and `pipeline/observability/` follow [py-code](../py-code/SKILL.md) and the `service-logging`,
`service-tracing` and `service-errors` skills. The three files in `observability/` are copies: change them at their
source. `observability.setup(settings, component=...)` wires them once at start-up and returns the function that flushes
them. An empty `OTEL_EXPORTER_OTLP_ENDPOINT` or `SENTRY_DSN` sends nothing. Kafka credentials are files on Swarm
(`KAFKA_SASL_PASSWORD_FILE`).

## Rules

- **Windows use event time.** Name the column, its unit (epoch seconds here) and the lateness; a later row is dropped on
  purpose and counted.
- **Exact numbers:** money and prices become integers (ticks) or `Decimal` in `transform.py`; no float arithmetic in the
  dataflow.
- **One status per arrival:** a row is `received` once, and then `published` or `dropped`.
- **The Kafka writer can repeat rows after a restart:** give each a key (`order_id`), and make consumers idempotent (the
  **make-operations-idempotent** principle).
- **No symbol, user, topic or window length as a metric label.**
- **`pathway` is pinned:** its API moves between minor versions, so run the tests again on every raise.

## Verify

```bash
uv run pytest tests/test_transform.py     # while you code: the tests of what you changed
make verify                               # ruff + pytest of the whole project: once, in its CI. test_pipeline.py needs pathway
python3 <this skill>/scripts/otlp_check.py --role transform --wait 60 &   # then start the pipeline
```

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.
