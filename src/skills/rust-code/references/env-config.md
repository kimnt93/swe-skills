# Rust settings from the environment

The variables are in `assets/env/*.env.example`, the code in `assets/template/crates/svc-core/src/config/`: `loader.rs`
and one file per infrastructure (`postgres.rs`, `redis.rs`, `kafka.rs`, `s3.rs`). Copy only what the service uses.

```rust
let mut l = Loader::new(&|n| std::env::var(n).ok());
let pg = Postgres::load(&mut l);
let s3 = S3::load(&mut l);
l.finish()?; // Err lists every missing or invalid variable by name, never a value
```

- A required variable is `req`, one with a default `str`, `num` or `flag`.
- A secret is `secret` (required, no default) or `opt_secret` (SASL only, enforced with `fail`). Both read `NAME` or
  `NAME_FILE` (a Swarm secret).
- **A settings struct has a manual `Debug`:** a derived one prints the secret.
- `.env.example` lists every variable, secrets blank, and `env_example_is_complete` proves that it loads.
