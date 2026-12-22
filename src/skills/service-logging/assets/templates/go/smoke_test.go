package logger

import (
	"bytes"
	"context"
	"errors"
	"strings"
	"testing"

	"github.com/rs/zerolog/log"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
)

// TestEnvironmentOrder: config, healthz, logs and traces read the environment's name in one order
// (the api-contract skill, "Env name"); a blank value counts as not set.
func TestEnvironmentOrder(t *testing.T) {
	before := log.Logger
	t.Cleanup(func() { log.Logger = before })

	for _, tc := range []struct{ name, development, env, run, want string }{
		{"development first", "dev", "stg", "prod", "dev"},
		{"env name over run env", "", "stg", "prod", "stg"},
		{"run env only", "", "", "prod", "prod"},
		{"nothing set", "", "", "", "local"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			t.Setenv("SERVICE_NAME", "svc")
			t.Setenv("DEVELOPMENT_ENVIRONMENT", tc.development)
			t.Setenv("ENV_NAME", tc.env)
			t.Setenv("RUN_ENV", tc.run)

			var out bytes.Buffer
			logger, err := ConfigureFromEnv()
			if err != nil {
				t.Fatal(err)
			}
			logger = logger.Output(&out)
			logger.Info().Msg("line")
			if want := `"development_environment":"` + tc.want + `"`; !strings.Contains(out.String(), want) {
				t.Fatalf("want %s in %s", want, out.String())
			}
		})
	}
}

// TestSmoke emits the line types a service produces; validate the output with logcheck:
//
//	SERVICE_NAME=feed-ws ENV_NAME=local NODE_NAME=docker-host-1 LOG_LEVEL=debug \
//	  go test -count=1 -run TestSmoke -v . \
//	  | python3 scripts/logcheck.py --service feed-ws --env local --node docker-host-1 \
//	      --require-trace
func TestSmoke(t *testing.T) {
	if _, err := ConfigureFromEnv(); err != nil {
		t.Skip(err)
	}
	log.Info().
		Uint64("messages_received", 361234).
		Uint64("messages_published", 361233).
		Int("channel_depth", 0).
		Msg("message statistics")
	api := Named("api.request")
	api.Warn().Float64("duration_ms", 1250.5).Str("request_id", "r-1").Msg("slow request")
	log.Debug().Bool("ok", true).Msg("debug line")
	log.Error().
		Err(errors.New("sink write failed")).
		Str("error_type", "*errors.errorString").
		Str("table", "orders").
		Msg("write failed")

	ctx, span := sdktrace.NewTracerProvider().Tracer("smoke").Start(context.Background(), "work")
	defer span.End()
	log.Info().Ctx(ctx).Msg("inside a span")
}
