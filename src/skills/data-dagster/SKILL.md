---
name: data-dagster
description: "Build, change or debug a batch or scheduled data pipeline in Dagster: assets, daily partitions, checks, schedules, backfills, lineage, metrics and alerts. Tested project template and Grafana dashboard."
compatibility: Python 3.11+, dagster 1.10 to 1.x (below 2.0), polars, psycopg 3. Template tests use Dagster's in-process execution and an in-memory OTel reader; no database or Docker needed. Tested with dagster 1.13, polars 2.2, opentelemetry-sdk 1.46. The compose stack and Dockerfile were not run by the authors.
metadata:
  group: data
  summary: "Dagster DAGs: assets, checks, schedules, template, dagster_* OTel metrics, dashboard"
  version: "1.0"
---

# Dagster pipelines

Dagster is for **batch, scheduled and backfilled data work**, modelled as **assets**: the tables and files you want to
exist.

| The need | Use |
|---|---|
| an hourly or daily job that builds tables or files, with lineage, retries, backfills | **Dagster** |
| a data-quality gate that blocks what comes after it | **Dagster**, an asset check with `blocking=True` |
| a continuous Kafka transform, a live window | `data-pathway` |
| training code | `py-code`, orchestrated here |
| a one-off script, a cron that calls one endpoint | a script, or the platform's scheduler |

## How to work

1. **Name the assets, not the tasks:** what exists after the run, what it depends on, its partition (a day here) and how
   old it may get. Write that down before code.
2. **Copy the template** `assets/template/` and rename the package and the assets.
3. **Assets are functions of their inputs and resources.** I/O goes through a `ConfigurableResource`
   ([assets](references/assets.md)).
4. **Partition by the data's natural unit.** A failed day runs again alone; a backfill is a range.
5. **Put checks beside the asset** (`@asset_check`).
6. **Schedule** with `build_schedule_from_partitioned_job` and a delay after the day ends; a sensor for a run that an
   event starts.
7. **Test** ([testing](references/testing.md)). Rules that must hold for every input (no look-ahead, a partition that
   runs twice is replaced, amounts): the [logic-proof](../logic-proof/SKILL.md) skill.
8. **Deploy** the webserver and the daemon from one image ([deploy](references/deploy.md), `deployment-setup`).

| About | Read |
|---|---|
| the exported metrics: names, labels, how each is computed | [metric-contract](references/metric-contract.md) |
| the dashboard and the alerts | [metrics](references/metrics.md) |
| a schedule's delay, a freshness target, a query window | [timeframes](references/timeframes.md) |

## Settings, logs, traces and errors

`dag/settings/` and `dag/observability/` follow [py-code](../py-code/SKILL.md) and the `service-logging`,
`service-tracing` and `service-errors` skills. The three files in `observability/` are copies: change them at their
source. `definitions.py` calls `observability.setup(settings, component="dagster")` once and registers the flush with
`atexit`. `PostgresSettings` is the source's database, `DAGSTER_PG_*` is Dagster's own. An empty
`OTEL_EXPORTER_OTLP_ENDPOINT` or `SENTRY_DSN` sends nothing.

## Rules

- **An asset is idempotent:** the same partition gives the same result and replaces it, never appends.
- **No I/O at import time:** definitions load in the webserver, the daemon and every run worker.
- **No secret in a definition or a log:** a resource gets the finished connection string from `settings/`.
- **Metric labels are `job` and `asset` only,** never a partition key, run id or error text.
- **Name the time:** the partition's timezone (UTC), the schedule's delay, each asset's freshness target.
- **Exact numbers:** money is an integer or `Decimal`; polars columns get their type at the boundary.
- **One code location per image, `dagster>=1.10,<2`.** Run the tests again on every raise: the event-log API of the
  metrics sensor goes away in 2.0.
- **Dagster's own storage is a separate PostgreSQL database,** with its own backups.

## Verify

```bash
uv run pytest tests/test_assets.py            # while you code: the tests of what you changed
make verify                                   # ruff + pytest of the whole project: once, in its CI
make validate                                 # the definitions load as Dagster loads them; needs .env, no database
python3 <this skill>/scripts/check_dashboard.py <this skill>/assets/grafana-dashboard.json src/dag/metrics.py
```

In commands, `<this skill>` is the folder of this `SKILL.md`.
