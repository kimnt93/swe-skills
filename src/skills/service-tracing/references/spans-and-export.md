# Spans and export

The variables and their defaults are in [env](env.md). What is marked "detailed" only on request.

## Pass the context on

- Use the SDK's W3C inject and extract; never write `traceparent` by hand and never force its sampled flag. Context is
  for correlation, never for authorization.
- **No secrets and no personal data in baggage:** it goes to every service behind you. Allow-list what you put in.
- Queues: inject into the message's headers, not its payload. Threads, processes and stored jobs: carry the context
  yourself, and detach it when the task ends, or the next task inherits it.
- A batch, a retry that runs separately or a job that waited long: **links** to the causes, not one parent picked at
  random.
- One span per call: a library's span and your own for the same call are two.

## Spans

- Name a span by its operation or route template, never a URL or an id.
- **No headers, bodies, SQL text or exception messages** in names, attributes or events: each of them can hold a secret.
- Set the status too: recording an exception does not set it. End the span when the work is done, also for async work.
- Detailed: spans for work that matters to the business, none for an endless loop. Logs take their ids from the active
  span; no span, no ids.

## Export

- **Auth headers are secrets:** mounted, never logged, never in an image. **Certificate checks stay on,** also when the
  connection fails.
- OTLP over HTTP and over gRPC need different exporters and ports. The general endpoint is a base URL, the traces
  endpoint is taken as given: check for a doubled or missing `/v1/traces`. A receiver that takes metrics may not take
  traces.
- Workers that fork start their own exporter. Shut down in this order: stop taking work, finish it, flush within the
  grace period.
- Sampling: follow the parent, with a ratio for root spans. Head sampling cannot keep the errors that come later, and a
  tail sampler cannot bring back spans the service dropped: promise neither.
