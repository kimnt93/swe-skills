# Go + Redis (go-redis v9)

Reference: `assets/template/internal/infrastructure/redisx/client.go`. Variables: `assets/env/redis.env.example`, read by
`config.LoadRedis`. Redis coordinates and caches; **PostgreSQL stays the source of truth.**

1. **One client per process**, with `DialTimeout`, `ReadTimeout`, `WriteTimeout` and `PoolSize`, closed on shutdown.
   Every call takes `ctx`, with a deadline on a request path.
2. **Keys:** `<service>:<entity>:<id>[:<facet>]`, lower-case, bounded length. **Every key has a TTL** unless it is
   documented as permanent, set atomically (`SET key v EX 60`, `SetNX`).
3. **`errors.Is(err, redis.Nil)` is a miss; any other error is an outage:** degrade or fail, never treat it as "not
   found".
4. **Locks are token-owned:** `SetNX(key, token, ttl)`, released by the Lua compare-and-delete script
   (`redisx.Client.Lock`) with a fresh short context, because the request's may be cancelled. The TTL is longer than the
   work it guards. A lock only saves work: money and state changes need a database row lock and an idempotency key.
5. **Several steps at once:** `redis.NewScript` or `TxPipeline`; counters use `INCR` or `HINCRBY`, never GET then SET.
6. **No `KEYS`,** no unbounded `SMEMBERS` or `LRANGE 0 -1`: `SCAN` with a count, or an index set.
7. **Values** are compact JSON or a hash, from structs without pointers or `omitempty`. Version a payload that outlives
   a deploy.
8. **Pub/sub loses messages:** what must not be lost goes through Kafka or a database row, and the message only wakes
   the consumer.
9. **Health:** `Ping(ctx)` is the `redis` check of `/healthz`.
10. **Traces:** `redisotel.InstrumentTracing(rdb)`, or `PeerSpan(ctx, "redis", "get")` from `service-tracing`.
11. **Tests:** a fake behind your own interface for units; exclusivity, release and expiry of a lock are proved on a
    real server.
