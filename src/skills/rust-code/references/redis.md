# Rust + Redis (redis-rs ConnectionManager)

Adapter: `assets/template/crates/svc-infra/src/redis_lock.rs`; settings: `.../config/redis.rs`; env: `assets/env/redis.env.example` ([env-config](env-config.md)). Tested live in the scaffold.

`ConnectionManager` (auto-reconnect) cloned per task; password URL-encoded into the connection URL (never logged); lock = `SET key token NX
EX ttl`, release = Lua compare-and-delete; every key has a TTL; no `KEYS` (use `SCAN`); errors map to the kind only.

A lock is an optimisation guard, not a correctness guarantee: money and state transitions need database row locks and
idempotency keys.

## Example usage

- “Add a per-key lock around the nightly export job.”
