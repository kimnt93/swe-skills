# Go refactor

Behaviour does not change. Each step compiles, passes the tests and could be committed alone.

1. **Pin the behaviour.** Run the tests of the packages you will touch (`go test -race ./internal/application/...`). No test
   around the code: write a table of what it does today, errors included, before you touch it ([test](test.md)).
2. **One smell, one commit**, never mixed with a bug fix or a library change. An old name stays only until its last
   caller has moved.
3. **After each step** run the tests of the packages you touched, `go vet ./...` (every package still compiles) and the
   linter.

| Found | Move it to |
|---|---|
| SQL, rules or formatting in a handler | handler -> use case -> port; the rule into `domain`, the SQL into `infrastructure` |
| a driver imported in domain or application | a port in `application/ports.go`, the adapter in `infrastructure`, wired in `bootstrap` |
| a large interface beside its implementation | the **consumer**, with only the methods it calls |
| package-level state, `init()` side effects | a constructor that takes its dependencies, composed in `bootstrap` |
| `time.Now()`, `rand`, `uuid` in logic | injected functions |
| `context.Background()` deep in a call chain | the request's `ctx`; a cleanup gets a fresh short context |
| swallowed errors, errors compared by text | `%w`, a sentinel or `*apperr.Error`, `errors.Is` and `errors.As` |
| a goroutine without an owner | a struct with `Run(ctx)`, stopped by `ctx.Done()`, waited for on shutdown |
| a file over about 400 lines, a `util` package | small packages, each named for its noun |
| ORM chains, pointer fields, `omitempty` | raw SQL constants and plain structs ([postgres](postgres.md)) |
| a query per row, a list without a limit | one query with `IN (?)`, `LIMIT`, an index |
| home-made JSON, HTTP or Redis wrappers | the stack's library ([stack](stack.md)) |

A refactor that needs a public API change, a schema change or a released migration is no refactor any more: stop and say
so. Delete no data.
