# Python + Redis (redis-py asyncio)

Reference: `assets/template/src/service/db/redis.py`. Variables: `assets/env/redis.env.example`, read by
`RedisSettings`. Redis coordinates and caches; **PostgreSQL stays the source of truth.**

1. **One client per process** (`redis.asyncio.Redis`) with `socket_timeout` and `socket_connect_timeout`; `aclose()`
   in the lifespan.
2. **Keys:** `<service>:<entity>:<id>[:<facet>]`, lower-case, bounded length. **Every key has a TTL** unless it is
   documented as permanent, set atomically (`set(key, v, ex=60)`).
3. **A miss is `None`, an outage is an exception:** degrade or fail, never treat a connection error as "not found".
4. **Locks are token-owned:** `SET key token NX EX ttl`, released by the Lua compare-and-delete script
   (`RedisClient.lock`). A lock only saves work: money and state changes need a database row lock and an idempotency
   key.
5. **Several steps at once:** Lua or `pipeline(transaction=True)`; counters use `INCR` or `HINCRBY`, never GET then
   SET.
6. **No `KEYS`**, no unbounded `SMEMBERS` or `LRANGE 0 -1`: `scan_iter(match=..., count=...)`.
7. **Values** are `msgspec` or `orjson` bytes, or hashes. Version a payload that outlives a deploy.
   `decode_responses` only where every value is text.
8. **Pub/sub loses messages:** what must not be lost goes through Kafka or a database row.
9. **Health:** `await r.ping()` is the `redis` check of `/healthz`.
10. **Tests:** `fakeredis` for units; exclusivity, release and expiry of a lock are proved on a real server.
