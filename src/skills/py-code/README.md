# py-code

You get Python code for machine learning and data in one house style, with polars and msgspec and without pandas and pydantic.
A new project starts from a tested template.

**Use it when:** you write, change, review or test Python. A new HTTP API is `go-code`, unless it serves a Python model; a scheduled pipeline is `data-dagster`, a stream `data-pathway`.

**Ask for it like this:** "Train a model on this dataset and evaluate it" or "Rewrite this pandas script with polars", or run `/swe:py-code`.

**In this folder:**
- `scripts/bench.py`: compares the speed of JSON, date and dataframe libraries on this machine.
- `references/`: layout, libraries, machine learning, data, API, databases, Kafka, workers and tests. `assets/template` is the project to start from, `assets/env` has the example settings.
