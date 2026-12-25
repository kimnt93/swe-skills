# service-logging

You get the same JSON log lines from every service in Go, Python, TypeScript and Rust, so one set of queries reads them all.

**Use it when:** a service needs logs, or its logs do not fit the format. For errors in Sentry use `service-errors`; to see who calls whom use `service-tracing`.

**Ask for it like this:** "Set up logging in this Python service" or "Move our old logger to the JSON format", or run `/swe:service-logging`.

**In this folder:**
- `scripts/logcheck.py`: reads log lines and names each one that breaks the format.
- `references/`: the format, a page for each language, and moving an old logger. `assets/`: a template for each language, the format as a schema, and example settings.
