# Rust + Redis (ConnectionManager)

Adapter: `assets/template/crates/svc-infra/src/redis_lock.rs`; settings: [env-config](env-config.md).

- One `ConnectionManager` (it reconnects), cloned per task. The password is URL-encoded into the connection URL, which
  is never logged; an error keeps only its kind.
- A lock is `SET key token NX EX ttl`, released by the Lua compare-and-delete script. **A lock only saves work:** money
  and state changes need a database row lock and an idempotency key.
- Every key has a TTL. No `KEYS`: use `SCAN`.
