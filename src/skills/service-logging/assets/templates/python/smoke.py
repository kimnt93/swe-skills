"""Smoke test: emit the line types a service produces, then validate them.

    SERVICE_NAME=feed-ws ENV_NAME=local NODE_NAME=docker-host-1 \\
      LOG_LEVEL=debug python smoke.py \\
      | python3 ../../../scripts/logcheck.py --service feed-ws \\
          --env local --node docker-host-1 --require-trace
"""

import logging
import os
from unittest import mock

import service_logging as slog

# one order for the environment's name (the api-contract skill, "Env name")
for variables, expected in (
    (("dev", "stg", "prod"), "dev"),
    (("", "stg", "prod"), "stg"),
    (("", "", "prod"), "prod"),
    (("", "", ""), "local"),
):
    names = ("DEVELOPMENT_ENVIRONMENT", "ENV_NAME", "RUN_ENV")
    with mock.patch.dict(os.environ, zip(names, variables, strict=True)):
        assert slog.environment_name() == expected, variables

slog.configure_from_env()
log = slog.get_logger()
log.info(
    "message statistics",
    messages_received=361234,
    messages_published=361233,
    channel_depth=0,
)
slog.get_logger("api.request").bind(request_id="r-1").warn(
    "slow request", duration_ms=1250.5
)
log.debug("custom field named time", time=5, ok=True)
try:
    1 / 0  # noqa: B018 - raises on purpose
except ZeroDivisionError as error:
    log.exception("division failed", error, divisor=0)

logging.getLogger("some.library").warning(
    "library warning", extra={"fields": {"attempt": 2}}
)

try:
    from opentelemetry.sdk.trace import TracerProvider

    with TracerProvider().get_tracer("smoke").start_as_current_span("work"):
        log.info("inside a span")
except ImportError:
    pass
