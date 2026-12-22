# Fiber API

Reference: `assets/template/internal/interfaces/httpapi`: `server.go` (middleware order and the only route table),
`health.go`, `docs.go`, `api/response.go` (envelope, error mapping), `handlers/`, `middleware/`; the JSON types are in
`internal/models/`. Paths, versions, `/docs`, `/healthz`, `/internal` and the port are the
[api-contract](../../api-contract/SKILL.md) skill's.

1. **Thin handlers:** bind, `h.Svc.X(c.Context(), ...)`, `api.SendResponse(c, status, data, err, msg)`. No SQL, no
   rules, no `time.Now()`. Services get `c.Context()`, never fasthttp's `c.RequestCtx()`.
2. **One envelope** `{success, status_code, message, data, error:{code, retryable}}`, every field always present (`data`
   is `null`, `error` is `{"code":"","retryable":false}` when unused). A business error is an `*apperr.Error` (status,
   stable `code`, safe message); sentinels map in `api.Map`; anything else is logged and answered as a generic 500.
   Codes are a contract: add, never rename.
3. **Request values die with the request.** `c.Params`, `c.Get`, `c.Query` and `c.Body` point into recycled buffers:
   `strings.Clone` before one goes into `Locals` or a goroutine. Prefer no goroutine in a handler.
4. **Middleware order:** request log (sees the final status), CORS, traces, auth (shared token, constant-time compare),
   identity, ownership, handler. Authenticate before you trust an identity header, and never log a token.
5. **Bind into a type from `models`.** An unknown field is no error, so the use case validates and normalises (trim,
   upper-case). A query parameter is parsed and range-checked.
6. **Status codes:** 400 malformed or invalid field, 401 auth, 404 missing or not yours (never 403), 409 state conflict,
   422 business rejection, 429, 502, 503 and 504 with `retryable: true`, 500 unexpected.
7. **JSON types are flat plain structs** without pointers or `omitempty`, so a client never checks for absence. Never
   `map[string]any`.
8. **Swagger:** every handler has `@Summary @Tags @Security @Param @Success @Failure @Router`. Run `make swagger` after
   a route or model change and commit `openapi/swagger.json`; `TestSwaggerListsEveryRoute` fails when a route is
   missing.
9. **Limits:** read and write timeouts and `BodyLimit` in `fiber.Config`; `app.ShutdownWithTimeout(15*time.Second)` on
   SIGTERM. Long work is queued, not done in a request.
10. **One log line per request** with the route template (`/v1/items/:id`), not the raw path. The OpenTelemetry
    middleware of `service-tracing` comes after CORS.

Table-test every status and error code with fakes for the ports (`server_test.go`):

```go
res, err := app.Test(httptest.NewRequest("POST", "/v1/items", body),
	fiber.TestConfig{Timeout: 5 * time.Second, FailOnTimeout: true})
```
