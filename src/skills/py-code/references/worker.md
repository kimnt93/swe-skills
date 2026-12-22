# Python workers

A worker is a separate **process** with its own command (`service worker --queues ...`, `service consume`), health
check and replica policy. The API never imports worker-only dependencies and never runs long work in a request.
Smoke-test the Celery part in the target project: the template has no Celery.

## Celery

- **Tasks carry ids and the trace context, not data:** `task(submission_id, traceparent)`; the worker loads the state
  from PostgreSQL.
- **A task may run twice:** guard it with a state change in the database
  (`UPDATE ... WHERE status = 'queued' RETURNING`), a unique key or `ON CONFLICT`. `acks_late=True` with
  `reject_on_worker_lost=True` only for such tasks.
- **Routing:** one queue per class of work, `worker_prefetch_multiplier=1` for long tasks, `--max-tasks-per-child`,
  `soft_time_limit` and `time_limit`, and a memory limit in the stack file of concurrency x memory per task +
  headroom.
- **Retries:** `autoretry_for=(TransientError,)`, backoff with jitter, a maximum. A permanent failure marks the row
  failed and stops. Never retry a validation error.
- **Beat is exactly one replica.** A reaper task publishes again what is stuck in `queued`.
- **Prefork:** build clients, traces and logs in `worker_process_init`, close them in `worker_process_shutdown`. Never
  share a connection pool across `fork()`.
- **Traces:** `CeleryInstrumentor().instrument()` in each child and in the publisher, and pass `traceparent` too, so
  that a task published again stays in its trace (`service-tracing`).
- **Results** go to PostgreSQL or object storage, never to the result backend.

## Kafka consumer process

`messaging/kafka.py` of the template with the rules of [kafka](kafka.md). SIGTERM sets the stop event: finish the
current message, commit, leave the group.

## Deployment

One compose service per command, same image, different `command:`. `HEALTH_DEPS` lists what that process uses. A
worker has no HTTP port, so its health check is `scripts/health.sh`. A single writer or single consumer runs
`replicas: 1` with `stop-first` updates (`deployment-setup`).
