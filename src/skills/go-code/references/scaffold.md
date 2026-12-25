# Go scaffold

Start from `assets/template`: it holds the stack ([stack](stack.md)) and the layers, and it builds.

```text
cmd/api/main.go            config -> logger -> bootstrap -> app -> graceful shutdown; a second process gets its own cmd/<name>
internal/config/           the only reader of the environment: loader.go, postgres.go redis.go kafka.go s3.go
internal/domain/<name>/    pure rules: no I/O, no framework, no logging, no clock
internal/domain/apperr/    business error: status, stable code, safe message
internal/application/      use cases + the ports they need (ports.go); imports domain only
internal/infrastructure/   postgres redisx kafkax s3x: adapters; SQL and driver tags live here only
internal/interfaces/httpapi/  server.go (Fiber, middleware order, routes), api/ (envelope), handlers/, middleware/
internal/models/           JSON contract types, also the Swagger source
internal/bootstrap/        the only place where adapters meet use cases
internal/logger/           copied from the service-logging skill: change it there
schemas/                   goose migrations, never edited once released
```

1. Copy `assets/template/.` into the new repository. Replace the module path
   (`grep -rl example.com/service . | xargs sed -i 's#example.com/service#<module>#g'`) and `example-service` in
   `.env.example`. Copy `<this skill>/scripts/structcheck` and `<this skill>/scripts/archcheck` into
   `tools/skills/go-code/scripts/`: `make verify` runs them there, so CI runs what you run.
2. Delete the adapters the service does not use, with their loader in `internal/config` and their lines in `config.go`,
   `bootstrap` and `.env.example`. A service without Kafka builds with `CGO_ENABLED=0`.
3. Keep the sample `item` as the pattern for the first feature ([feature](feature.md)), or rename it.
4. `go mod tidy`, `cp .env.example .env`, fill the blank secrets, then before the first commit:
   `make verify && CGO_ENABLED=1 go build -trimpath -o bin/api ./cmd/api`.
5. Deployment: `deployment-setup` (Dockerfile, Compose, CI, `health.sh`, a one-shot `migrate` job). Traces:
   `service-tracing` (`internal/telemetry`).

What the template already does, so keep it: the `Loader` collects every missing variable by name and prints no value;
`TestEnvExampleIsComplete` keeps `.env.example` complete; an infrastructure error becomes a generic 500; on SIGTERM it
stops accepting, finishes requests (15 s), drains the producer, then closes the pools; the API follows the
[api-contract](../../api-contract/SKILL.md) skill (there is no `/readyz`).
