# Litestar API

Reference: `assets/template/src/service/api/`. A route validates, calls one use case and answers; the rules live in
`domain/` and `application/`. Paths, versions, `/docs`, `/healthz`, `/internal` and the port are the
[api-contract](../../api-contract/SKILL.md) skill's.

1. **App factory + lifespan.** `create_app(settings=None, *, items_service=None, checks=None)`: production builds the
   adapters in the `lifespan` and stores them on `app.state`, tests pass fakes. A route never builds an adapter or
   reads the environment. Serve with `uvicorn service.api.app:create_app --factory --proxy-headers`. Never name a
   state attribute like a `State` method (`items`, `keys`, `get`): use `use_cases`.
2. **Models are `msgspec.Struct`s** (`api/schemas.py`), with the limits in the type:
   `Annotated[str, Meta(min_length=1, max_length=64)]`. An optional constrained value is
   `Annotated[str, Meta(...)] | None`, never `Annotated[str | None, Meta(...)]`. A generic `Page[T]` breaks Litestar's
   schema (PEP 695 names): write one small class per list (`ItemsPage`). A keyword as a field:
   `rename={"return_": "return"}`. A mutable default is `msgspec.field(default_factory=...)`; a Struct as a default
   needs `frozen=True`.
3. **Parameters are explicit:** `FromPath[str]`, `FromQuery[int]`, `JSONBody[Model]`, `NamedDependency[Items]`, and
   path templates carry the type (`/v1/items/{item_id:str}`). Auth is a router-level **guard**
   (`guards=[token_guard]`), so a route cannot forget it.
4. **One envelope** `{success, status_code, message, data, error:{code, retryable}}` through `envelope.ok/failure`,
   every field always present (`data` is `null`, `error` is `{"code": "", "retryable": false}` when unused). A
   business error is `ApiError(status, code, message)`. **Register each domain exception type** in
   `exception_handlers`, with `HTTPException` (the framework's 400, 404, 405) and `Exception` (log the cause, answer a
   generic 500, never its message); an unregistered one becomes a 500. Codes are a contract: add, never rename. A
   service that answers RFC 9457 problems does the same with `application/problem+json`.
5. **Status codes:** malformed body or wrong type 400 `invalid_request` (or the service's 422 problem), a broken rule
   422 `validation_error`, a missing or foreign resource 404 (never 403), a conflict 409, auth 401. Cap sizes. A route
   that must answer 415, 400 and 422 in a fixed order, or list every problem at once, reads `await request.body()` and
   validates with `msgspec.convert`.
6. **Async.** A blocking route is a plain `def` with `sync_to_thread=True`; blocking work inside an async route goes
   through `await litestar.concurrency.sync_to_thread(fn, ...)`. A **generator dependency runs on the event loop** and
   is cleaned up after the response: open a database transaction inside the route (`with db.session() as s:`) so that
   it commits before the response, never in a generator dependency.
7. **Return Structs.** Litestar encodes them with msgspec. Stream a big result (`litestar.response.Stream`).
8. **OpenAPI** is `OpenAPIConfig(path="/docs", render_plugins=[SwaggerRenderPlugin()])`, versions are `API_VERSIONS`
   in `api/versions.py`. Every route has a return annotation, tags and `responses={404: ResponseSpec(Model, ...)}`;
   fields carry `Meta(description=..., examples=[...])`. A body the route reads itself is added to the document after
   the app is built.
9. **Token:** compared with `hmac.compare_digest`, never logged, checked before any identity header is trusted.
10. **Middleware** is pure ASGI with no business logic. One request log writes the route **template**
    (`scope["path_template"]`), status and duration. OpenTelemetry
    (`litestar.plugins.opentelemetry.OpenTelemetryInstrumentationMiddleware`) is outermost, and the log middleware
    renames the server span to the template.
11. **Lists** are bounded (`Annotated[int, Parameter(ge=1, le=500)] = 100`, `offset` or a cursor) with an explicit
    order.
12. **Shutdown:** uvicorn `timeout_graceful_shutdown=15`; the lifespan closes the pools and drains the producer.

Test with `litestar.testing.TestClient(create_app(Settings(), items_service=svc_with_fakes))`: status and error `code`
per case, and a generic 500 that leaks nothing (`raise_server_exceptions=False`).
