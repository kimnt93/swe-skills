# Go feature

Read one sibling per layer first, and write what reads like it. Each layer compiles and is tested before the next
depends on it.

1. **Contract:** inputs, outputs, error cases, who calls it, duplicates, several replicas at once, money and time. An
   external rule (a standard, a regulation) is named in a comment.
2. **Domain** (`internal/domain/<pkg>`): the rule as pure code and a table test. `Now` is injected. A new business
   failure is a sentinel or an `*apperr.Error` with a stable code.
3. **Application** (`internal/application`): the use case and, if it needs I/O, a small **port declared where it is used**
   (`ports.go`). Flow and validation, no SQL. Tests use hand-written fakes.
4. **Infrastructure** (`internal/infrastructure/...`): the port, with raw SQL constants and plain row structs
   ([postgres](postgres.md), [redis](redis.md), [kafka](kafka.md)), and `var _ application.X = (*Y)(nil)`. A schema
   change is a new goose file. "Do once" across replicas is a database or Redis claim, never a flag in memory.
5. **Interface** ([fiber-api](fiber-api.md)): the types in `internal/models`, a thin handler, the route in the one route
   table, the error in `api.Map`, Swagger comments, then `make swagger`.
6. **Composition:** the adapter is wired in `internal/bootstrap`, nowhere else.
7. **Tests** ([test](test.md)): `app.Test` for the endpoint, and an integration test when SQL, locking, Redis or Kafka
   behaviour is involved. A new safeguard needs a test that fails without it.
8. **Logs and settings:** structured logs with identity fields only, no secret or payload; a metric for a new pipeline
   stage and a span for a new outbound call (`service-tracing`); every new setting in `.env.example`, the README and the
   deployment variables.

A cleanup after cancellation uses a fresh short context. No `panic` in a request or consumer path. Every goroutine has
an owner, a stop condition, and is waited for on shutdown.
