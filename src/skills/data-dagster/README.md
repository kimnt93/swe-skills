# data-dagster

You get a data pipeline that runs on a schedule in Dagster, with checks on the data, metrics and a dashboard.
It starts from a tested project.

**Use it when:** tables or files have to be built every hour or every day, or again for past days. For results that must be up to date all the time use `data-pathway`.

**Ask for it like this:** "Build a daily Dagster job that computes the revenue per shop" or "Our Dagster asset failed for one day, find out why and run that day again", or run `/swe:data-dagster`.

**In this folder:**
- `scripts/check_dashboard.py`: checks that the code sends every metric that the dashboard shows.
- `references/`: assets, tests, metrics, timing and deployment. `assets/template` is the project to start from, `assets/grafana-dashboard.json` the dashboard.
