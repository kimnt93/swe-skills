---
name: go-code
description: "Write, change, review or test Go: a new API or service (Fiber v3), an endpoint, Postgres, Redis, Kafka, S3, config, SQL, a refactor. The default language for every HTTP API; house layout, libraries, tested template."
metadata:
  group: language
  summary: "Default for APIs, services and Kafka consumers: Go with Fiber v3, Postgres, Redis, S3"
  version: "1.0"
---

# Go code

**Go with Fiber v3 is the default for every new HTTP API, service, Kafka consumer and worker.** ML goes to `py-code`, a
measured hot path to `rust-code`, a web UI to `ts-code`, which calls this service through its OpenAPI file.

## How to work

1. **The project's conventions win.** Read `go.mod`, `AGENTS.md` and one sibling file per layer you touch. The defaults
   here are for new code.
2. **Read the page that matches the request**, and start from the tested files in `assets/template` instead of writing
   an adapter from scratch.
3. **Work inside-out:** domain, application port, adapter, handler, composition.
4. **Verify** with the checks at the end. Report what ran and what did not.

| The request | Read |
|---|---|
| a new service or project, its layout and shutdown | [scaffold](references/scaffold.md) |
| which library, names, speed | [stack](references/stack.md) |
| an endpoint, handler, middleware, Swagger | [fiber-api](references/fiber-api.md); the contract behind it (`/v1`, `/docs`, `/healthz`, `/internal`, port 3000): the `api-contract` skill |
| PostgreSQL | [postgres](references/postgres.md); a schema change: `db-migrations`; an ORM, only when asked: `db-orm` |
| Redis, Kafka, S3 or RustFS | [redis](references/redis.md), [kafka](references/kafka.md), [s3](references/s3.md) |
| a feature through all layers | [feature](references/feature.md) |
| tests, benchmarks, a command-line program | [test](references/test.md) |
| a refactor | [refactor](references/refactor.md) |
| **any SQL query**, or code that is hard to read | [readable-code](references/readable-code.md) |
| amounts, limits, rounding, state changes, retries, duplicates, permissions | the [logic-proof](../logic-proof/SKILL.md) skill |
| logs, traces, error reports, Dockerfile, Compose, CI | `service-logging`, `service-tracing`, `service-errors`, `deployment-setup` |

## House rules

- **Libraries:** Fiber v3, go-pg v10 with raw SQL, go-redis v9, confluent-kafka-go v2 (cgo), AWS SDK v2, zerolog, goose,
  OpenTelemetry ([stack](references/stack.md)).
- **Structs have plain value fields: no pointers and no `omitempty`** (rows, JSON models, config), so every field has a
  zero value. Columns are `NOT NULL DEFAULT ...`. `structcheck` fails a breach; a field that truly needs a pointer says
  why with `//structcheck:allow <reason>`.
- **Layers:** `interfaces -> application -> domain`. Adapters implement the application's ports. The domain does no I/O
  and reads no clock. `archcheck` fails an import that crosses them; only `bootstrap`, `cmd` and `e2e` wire everything
  together.
- **Environment only:** the `config` package is the one reader of environment variables, one loader per infrastructure.
  A secret is read from `NAME` or `NAME_FILE` (a Swarm secret), with **no default**, and an error names the variable,
  never its value. The variable names are in `assets/env/`; copy only the loaders the service uses. `.env.example` lists
  every variable, secrets blank.
- **100 columns,** which `gofmt` does not wrap for you; at most two operands in a condition; errors wrapped with `%w`;
  `ctx` first.
- **SQL is a named multi-line `const`,** one clause and one column per line, values as `?` placeholders.

## Verify

These check a whole project, so they run [once, in CI](../build-slot/SKILL.md#steps). While you code, run the first two lines
for the packages you changed (`./internal/application/...`). In a project made from the template, `make verify` runs the first
four lines; in any other, run them from its folder.

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

```bash
golangci-lint fmt --diff ./... && golangci-lint run ./...      # formatting and lint: no output / 0 issues
go vet ./... && go test -race ./...
go -C <this skill>/scripts/structcheck run . "$PWD"            # each checker is a module of its own: -C enters it, so
go -C <this skill>/scripts/archcheck run . "$PWD"              # the project's folder is given as an absolute path
docker compose -f docker-compose.infra.local.yaml up -d && scripts/health.sh --wait postgres,redis,kafka,s3     # deployment-setup templates
set -a; . ./.env; set +a; go test -tags integration -race ./internal/e2e/...                                      # live adapters
```

**No `golangci-lint` on the machine:** install the version these files were checked with,
`go install github.com/golangci/golangci-lint/v2/cmd/golangci-lint@v2.14.0` (it lands in `$(go env GOPATH)/bin`). Where
you cannot, `gofmt -s -l .` (prints nothing), `go vet` and the two checkers count instead, and the pull request says
that the linter did not run. `make verify` does the same and prints that line; with `CI` set it fails.
