# Dagster metrics and dashboard

Names, labels and how each value is computed: [metric-contract](metric-contract.md).

## Dashboard

`assets/grafana-dashboard.json`, uid `dagster-orchestration`: runs, failed runs, success rate, materialisations, failed
checks, stalest asset; runs per hour by status; run duration p50/p95; asset freshness table; materialisations per hour;
failures per hour; sensor heartbeat. Filters: Datasource, Service (`label_values(dagster_runs_total, service_name)`).
Import it in Grafana (Dashboards, New, Import); re-importing the uid replaces it.

`check_dashboard.py` (the skill's Verify section) proves that every queried metric is emitted.

## Alerts to create

The queries and windows are in [timeframes](timeframes.md#windows-for-alerts).

- Failed runs in the last hour above 0 for a production job.
- Stalest asset above its expected period (daily asset: 30 h).
- Sensor heartbeat older than 5 minutes (the daemon is down; every other panel is stale).
- Failed blocking checks above 0.
