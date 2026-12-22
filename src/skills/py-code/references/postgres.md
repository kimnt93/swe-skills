# Python + PostgreSQL (psycopg 3)

Reference: `assets/template/src/service/db/postgres.py`. Variables: `assets/env/postgres.env.example`, read by
`PostgresSettings` in `assets/template/src/service/settings/postgres.py`, which raises one `SettingsError` that names
every missing variable and never a value. `conninfo` holds the password: never log it.

1. **SQL lives only in the adapter**, laid out as [readable-code](readable-code.md) says. A column or table name
   chosen by code uses `psycopg.sql.Identifier`.
2. **Async pool:** `AsyncConnectionPool(conninfo, min_size, max_size, open=False, kwargs={"row_factory": dict_row})`,
   opened in the lifespan (`await pool.open(wait=True)`), closed on shutdown, `async with pool.connection() as conn:`
   per operation. A sync script may use `psycopg_pool.ConnectionPool`.
3. **One transaction per business operation:** the connection context commits on success and rolls back on an error;
   `async with conn.transaction():` for an explicit scope. No Redis, Kafka or HTTP call inside it.
4. **Rows are not domain types.** Map `dict_row` to a frozen `@dataclass(slots=True)` at the edge (`_to_item(row)`);
   the domain never imports psycopg. Timestamps are `timestamptz`.
5. **Bounded, no N+1:** `WHERE id = ANY(%s::uuid[])` for a set, `LIMIT` on every list, an index on filter columns in
   the migration, `executemany` or `COPY` (`cursor.copy`) for bulk.
6. **Idempotent writes:** `INSERT ... ON CONFLICT (id) DO UPDATE SET ...`. A work queue is
   `... ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED` inside a transaction.
7. **Errors:** a missing row raises the domain's `NotFoundError`, a duplicate maps from
   `psycopg.errors.UniqueViolation`, and driver text never reaches a client.
8. **Exact numbers:** `numeric` in SQL, `decimal.Decimal` or scaled integers in Python. Never floats for money.
9. **Health:** `await conn.execute("SELECT 1")` is the `postgres` check of `/healthz`.

A schema change is a new goose file in `schemas/`, applied by a one-shot job before the service rolls out: the
`db-migrations` skill. Columns are `NOT NULL DEFAULT ...` where a default exists, so a value is never `None` by
accident.
