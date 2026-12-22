# Go tests

Test behaviour at the lowest layer that can show it. Reference: `assets/template` (`*_test.go`,
`internal/e2e/e2e_test.go`).

## Unit tests

- **Table-driven with named cases;** a failure says expected and got.
- **Fakes, not mock frameworks:** a port is a small interface, so a fake is ten lines in the test file (`fakeRepo`,
  `fakeEvents`).
- **Inject time and randomness** (`Now func() time.Time`, an id generator, a `Sampler` with a fixed source). Never sleep
  to wait for a result: a channel, a `sync.WaitGroup`, or polling with a deadline.
- **Domain:** every rule and boundary. **Application:** fakes, and the side effects (events published, calls made).
  **Handlers:** `app.Test`, with status, envelope and error `code`.
- **`-race` always.** Code with many goroutines also runs with `-count=10`.
- **Config:** a missing password fails by name, and no secret value is in the error.
- **Risky logic has property tests**, one per rule (`rapid`): the
  [Go example](../../logic-proof/assets/properties/go/payout/rules_test.go) of the
  [logic-proof](../../logic-proof/references/property-tests.md) skill.
- A new safeguard needs a test that fails when it is removed.

## Command-line programs

`main` only calls `run`, so a test gives arguments and reads output and exit code without a process:

```go
func main() { os.Exit(run(os.Args[1:], os.Stdout, os.Stderr)) }

func run(args []string, stdout, stderr io.Writer) int { ... } // flag.NewFlagSet(name, flag.ContinueOnError), SetOutput(stderr)
```

```go
func TestRun(t *testing.T) {
	cases := []struct {
		name string
		args []string
		code int
		out  string
		err  string
	}{
		{"adds", []string{"-by", "2", "40"}, 0, "42\n", ""},
		{"not a number", []string{"x"}, 2, "", "not a number"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			var stdout, stderr strings.Builder
			code := run(tc.args, &stdout, &stderr)
			if code != tc.code || stdout.String() != tc.out || !strings.Contains(stderr.String(), tc.err) {
				t.Fatalf("exit %d, out %q, err %q", code, stdout.String(), stderr.String())
			}
		})
	}
}
```

One functional test runs the real program: `go build -o` into `t.TempDir()`,
`exec.CommandContext(t.Context(), bin, args...)`, then the output and `cmd.ProcessState.ExitCode()`.

## Integration tests (`//go:build integration`)

Real PostgreSQL, Redis, Kafka and S3 for SQL, locking, expiry and delivery, in `internal/e2e` or beside the adapter.
They skip themselves when the environment is not set. The commands are in the skill's Verify section; add `-count=1`,
and `docker compose -f docker-compose.infra.local.yaml down -v` cleans up.

| Adapter | Assert |
|---|---|
| PostgreSQL | the migration applies; round trip; `ErrNoRows` becomes the sentinel; **zero values are stored, not NULL**; the upsert is idempotent; `SKIP LOCKED` claim; a transaction rolls back on an error |
| S3 / RustFS | put, get, list, delete; a missing key becomes `ErrNotFound`; bucket health check |
| Redis | a second lock holder is refused; release frees it; the TTL expires |
| Kafka | create and seed the topic first, publish until the consumer receives; key and value intact; commit only after the handler |

Start from an empty disposable database: `freshDatabase` in the template drops the schema, behind a guard that refuses
any name that is not disposable. Use unique names per run (`uuid` topics, keys, groups).

## Benchmarks and CI

`go test -bench . -benchmem ./...` for a hot path, before and after with `benchstat`. A hot loop does not allocate, log
or query per step. CI runs `make verify`, `govulncheck ./...` and `go build ./cmd/...` in the image the Dockerfile
builds with, then the integration job on a runner with Docker.
