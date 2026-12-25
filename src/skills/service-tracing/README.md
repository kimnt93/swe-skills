# service-tracing

You get a view of which services call each other, from OpenTelemetry traces in Go, Python, TypeScript or Rust.
Details inside a service come only when you ask for them.

**Use it when:** you want tracing, or a service or a call is missing from the graph. For log lines use `service-logging`; for errors in Sentry use `service-errors`.

**Ask for it like this:** "Add tracing to these two services" or "The orders service is missing from the service graph, fix it", or run `/swe:service-tracing`.

**In this folder:**
- `scripts/find_dependencies.py`: reads repositories and drafts the map of who calls whom.
- `scripts/otlp_trace_check.py`: receives traces on this machine and checks that every expected call is in them.
- `references/`: the map, the settings, a page for each language, and how to check. `assets/`: a template for each language, and example settings.
