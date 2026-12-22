# Python feature

Read one sibling per layer first, and write what reads like it. Each layer is tested before the next depends on it.

1. **Contract:** inputs, outputs, error cases, duplicates, several replicas at once, money, time and units. An
   external rule (a standard, a regulation) is named in a comment.
2. **Domain** (`domain/`): the rule as pure code, a typed exception for each business failure, parametrised tests.
   `now` is an argument.
3. **Application** (`application/`): the use case and, if it needs I/O, a **`Protocol` port declared where it is
   used**. Flow and validation, no SQL. Tests use hand-written fakes (`FakeRepo`).
4. **Adapter** (`db/`, `messaging/`): plain parameterised SQL, redis or confluent-kafka behind the port. A schema
   change is a new goose file. Writes are idempotent (`ON CONFLICT`), and "do once" across replicas is a database or
   Redis claim, never a module-level flag.
5. **API** ([litestar-api](litestar-api.md)): msgspec schemas, a thin route with an explicit `NamedDependency`, the
   new domain exception registered in the handlers, `responses=` for each documented error.
6. **Composition:** the adapter is wired in the lifespan of `api/app.py`, nowhere else.
7. **Tests** ([test](test.md)): an `integration` test when SQL, locking, Redis or Kafka behaviour is involved. A new
   safeguard needs a test that fails without it.
8. **Logs and settings:** structured logs with identity fields only, no secret or payload in a log line or an error
   message, a dependency span for a new outbound call, every new setting in `.env.example` and in the deployment
   variables.
