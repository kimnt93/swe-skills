/**
 * Smoke test: emit the line types a service produces, then validate them:
 *
 *   SERVICE_NAME=feed-ws ENV_NAME=local NODE_NAME=docker-host-1 LOG_LEVEL=debug npx tsx smoke.ts \
 *     | python3 ../../../scripts/logcheck.py --service feed-ws --env local --node docker-host-1 --require-trace
 */
import assert from 'node:assert/strict';
import { trace } from '@opentelemetry/api';
import { NodeTracerProvider } from '@opentelemetry/sdk-trace-node';
import { configureFromEnv, environmentName, getLogger } from './serviceLogging.js';

// one order for the environment's name (the api-contract skill, "Env name")
const all = { DEVELOPMENT_ENVIRONMENT: 'dev', ENV_NAME: 'stg', RUN_ENV: 'prod' };
assert.equal(environmentName(all), 'dev');
assert.equal(environmentName({ ...all, DEVELOPMENT_ENVIRONMENT: '' }), 'stg');
assert.equal(environmentName({ RUN_ENV: 'prod' }), 'prod');
assert.equal(environmentName({}), 'local');

configureFromEnv();
const log = getLogger();
log.info({ messages_received: 361234, messages_published: 361233, channel_depth: 0 }, 'message statistics');
getLogger('api.request').warn({ request_id: 'r-1', duration_ms: 1250.5 }, 'slow request');
log.debug({ ok: true }, 'debug line');
log.error({ error: new Error('sink write failed'), table: 'orders' }, 'write failed');

new NodeTracerProvider().register();
trace.getTracer('smoke').startActiveSpan('work', (span) => {
  log.info('inside a span');
  span.end();
});
