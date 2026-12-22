# Go stack

Use these unless the project already has a working different choice, and never two libraries for one concern in one
service. The project's `go.mod` decides the versions.

*Verified on 2026-12-22 with: the template's unit tests under `-race` on Go 1.26, fiber 3.8, sonic 1.16, go-pg 10.15,
go-redis 9.24, confluent-kafka-go 2.16, zerolog 1.35. `golangci-lint` 2.14 and the live tests last ran on 2026-11-02,
against PostgreSQL 17, Redis 8, Kafka 4.1 and RustFS.*

| Concern | Library | Rule |
|---|---|---|
| language | Go 1.26+ | |
| HTTP API | `github.com/gofiber/fiber/v3` | thin handlers, one envelope ([fiber-api](fiber-api.md)) |
| JSON | `encoding/json`; `github.com/bytedance/sonic` through Fiber's `JSONEncoder` and `JSONDecoder` | another path moves to sonic only after a benchmark; sonic runs on amd64 and arm64 |
| PostgreSQL | `github.com/go-pg/pg/v10` with **raw SQL** | in maintenance mode, so it stays behind the repository port ([postgres](postgres.md)). `pgx` v5 where the repository already uses it, never both for the same data |
| migrations | `github.com/pressly/goose/v3` | SQL files in `schemas/`, a one-shot job; a released file is never edited |
| Redis | `github.com/redis/go-redis/v9` | locks, caches, wake-ups ([redis](redis.md)) |
| S3, RustFS | `github.com/aws/aws-sdk-go-v2/service/s3` | own endpoint, path-style ([s3](s3.md)) |
| Kafka | `github.com/confluentinc/confluent-kafka-go/v2` | needs `CGO_ENABLED=1` and `libstdc++` in the image ([kafka](kafka.md)) |
| logs | `github.com/rs/zerolog` | the `service-logging` format |
| traces, metrics | OpenTelemetry (OTLP) | `service-tracing` |
| settings | the environment only, `joho/godotenv` locally | one `config` package; `NAME_FILE` for secrets |
| ids | `github.com/google/uuid` | text at the edge |
| API document | `swaggo/swag` + `gofiber/contrib/v3/swaggo` | `make swagger` after a route or model change |
| concurrency | `golang.org/x/sync/errgroup`, `sync.WaitGroup` | every goroutine has an owner and a stop condition |
| WebSocket, MQTT feeds | `lxzan/gws` (or `gorilla/websocket`), `eclipse/paho.mqtt.golang` | |
| tests | standard `testing`, hand-written fakes | no mock framework, no `testify` ([test](test.md)) |

## Names and shape the linter does not decide

- A package is a short singular noun (`order`; not `orders`, `utils`, `common`), and its names do not repeat it
  (`order.New`).
- Accept interfaces, return concrete types. No `init()` side effects and no package-level mutable state. `ctx` is never
  stored in a struct.
- An error is wrapped as `fmt.Errorf("verb object: %w", err)`. An ignored one says why.

## Speed

- Do not decode what you only forward: carry `[]byte`. For a few fields of a large document use `tidwall/gjson`.
- In a hot loop: preallocate (`make([]T, 0, n)`), reuse buffers (`sync.Pool`), no log line and no query per step.
- Parse a timestamp once at the edge and keep UTC; between your own services send integers (ns or ms).
- Measure first: `go test -bench . -benchmem`, `pprof`.

The standard library comes first. A new dependency needs a reason, a maintained project, a known licence, and a port in
front of it when it does I/O. Raise the Go version everywhere at once: `go.mod`, the Dockerfile's `GO_IMAGE`, the CI
image.
