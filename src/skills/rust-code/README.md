# rust-code

You get Rust code for what has to be fast: a hot loop, a service with little delay, or a Rust core for a Python package.
It starts from tested templates.

**Use it when:** you write, change, review or test Rust, or a slow part of Go or Python has to move to it. An ordinary new API is `go-code`.

**Ask for it like this:** "Move this slow Python loop to Rust and call it from Python" or "Add a Redis cache to our axum service", or run `/swe:rust-code`.

**In this folder:**
- `references/`: layout, libraries, databases, Kafka, tests, and Rust for Python. `assets/template` is a service and `assets/pyrust-template` a Python package to start from; `assets/pyrust-polars` adds polars frames, `assets/env` has the example settings.
