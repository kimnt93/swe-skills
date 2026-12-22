# Go + PostgreSQL (go-pg v10, raw SQL)

Write **raw SQL**, not query-builder chains: it can be reviewed, pasted into `psql` and explained. go-pg only pools
connections, binds parameters and scans rows. Reference: `assets/template/internal/infrastructure/postgres/store.go`.
Variables: `assets/env/postgres.env.example`, read by `config.LoadPostgres`, whose `Loader` names every missing variable
and never a value. Never log the DSN. `sslmode=disable` is for local use; any other mode sets
`tls.Config{ServerName: host, MinVersion: tls.VersionTLS12}`.

## Row structs

```go
// itemRow maps the columns of items.
type itemRow struct {
	ID        string    `pg:"id,use_zero"`
	Name      string    `pg:"name,use_zero"`
	CreatedAt time.Time `pg:"created_at,use_zero"`
	Label     string    `pg:"-"` // not a column, filled in Go
}
```

1. **One plain struct per query shape.** Every field names its column; `pg:"-"` marks what is not one.
2. **`use_zero` on every written column.** Without it go-pg writes `""`, `0`, `false` and the zero time as **NULL**
   (seen on a live PostgreSQL), which breaks a `NOT NULL` column or changes the meaning.
3. **No pointers, no `sql.NullString`, no `omitempty`.** Columns are `NOT NULL DEFAULT ...`. An old nullable column is
   read with `COALESCE(col, '')`, the one expression allowed in a select list.
4. **Rows are not domain types:** convert at the edge (`row.toDomain()`).

## Queries

The layout of a query is in [readable-code](readable-code.md).

```go
db.ExecContext(ctx, sqlInsertItem, &row)              // ?id ?name ?created_at read the struct's fields
db.QueryOneContext(ctx, &row, sqlGetItem, id)         // pg.ErrNoRows when absent
db.QueryContext(ctx, &rows, sqlListItems, pg.In(ids)) // WHERE id IN (?): many rows, one query
db.QueryOneContext(ctx, pg.Scan(&n), sqlCountItems)   // a scalar
```

- **Never concatenate input into SQL.** A column or table name chosen by code uses `pg.Ident`, a fragment chosen by code
  `pg.Safe`.
- **Every list has a `LIMIT`,** its filter columns an index in the migration, and no query runs per row.
- **Idempotent writes:** `INSERT ... ON CONFLICT (id) DO UPDATE SET ...`.
- **A work queue** is `SELECT ... ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED` inside a transaction
  (`ClaimOldest`).
- **One transaction per business operation:** `db.RunInTransaction(ctx, func(tx *pg.Tx) error {...})`. No other
  repository, Redis, Kafka or HTTP call inside it. Several rows are locked in one global order.
- **Errors:** `errors.Is(err, pg.ErrNoRows)` becomes `application.ErrNotFound`; wrap the rest; driver text never reaches
  a client.
- **Exact numbers:** `numeric` in SQL, a decimal or a scaled integer in Go. Never floats for money.
- **Timestamps:** `timestamptz`, UTC in and out (`row.CreatedAt.UTC()`).
- **Health:** `db.Ping(ctx)` is the `postgres` check of `/healthz`.
- **Traces:** wrap a repository method in `PeerSpan(ctx, "postgres", "select orders")` (`service-tracing`). Not go-pg's
  own hook (`extra/pgotel`): it writes the query with its values into the span. No SQL text or argument in a span.

## Migrations

A schema change is migration + row struct + SQL constant + port + test in one change. The goose file in `schemas/` runs
from `cmd/api migrate` as a one-shot job before the service rolls out (`postgres.Migrate`, which uses pgx's
`database/sql` driver for this only). Safe patterns and the linter: the `db-migrations` skill. An ORM, only when asked:
`db-orm`.
