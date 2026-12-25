# data-pathway

You get a Python pipeline that reads from Kafka, keeps its results up to date as rows arrive, and writes them back to Kafka.
It comes with a project template, metrics and a dashboard.

**Use it when:** a stream needs windows, joins or totals that are always current. For hourly or daily jobs use `data-dagster`; a consumer that only calls an API or saves rows is `go-code`.

**Ask for it like this:** "Build a Pathway pipeline that gives the average price per minute from our trades topic" or "Our Pathway job drops late rows, find out why", or run `/swe:data-pathway`.

**In this folder:**
- `scripts/otlp_check.py`: receives the metrics of a running pipeline on this machine and checks them.
- `references/`: the pipeline, metrics, timing and deployment. `assets/template` is the project to start from, `assets/grafana-dashboard.json` the dashboard.
