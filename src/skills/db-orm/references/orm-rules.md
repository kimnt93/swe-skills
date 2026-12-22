# ORM rules (GORM, SQLAlchemy 2)

Inside an ORM project these stay raw SQL: reports, bulk loads, hot paths, window functions, `COPY`, `SKIP LOCKED`
queues. Write them with `db.Raw(...)` or `text(...)` as a multi-line constant.

## Layers

- A model type is **not** a domain type: convert at the edge (`toItem`, `_item`).
- Use-case tests use fakes behind the port, not the ORM.
- **Another database** needs a new connection line (GORM dialector, SQLAlchemy URL), its goose migrations, and a look at
  each place where SQL differs: the upsert, `RETURNING`, JSON and array types, placeholders. Keep each of those in one
  small method.

## Models

- Every column is `NOT NULL`, with a default where it makes sense, and is named in the tag or `mapped_column`. The table
  name is pinned.
- Timestamps are UTC (`timestamptz`). Money is `numeric` mapped to a decimal type, never a float.
- An id is a `uuid` column and a string in the domain (`Uuid(as_uuid=False)` in SQLAlchemy).
- **GORM:** `Create(&struct)` writes every field; `Updates(struct)` **skips** zero fields, so update with
  `map[string]any` or `Select(...)`. `assets/go-gorm/zero_values_test.go` proves both.

## Queries

1. **One query per set** (`IN`, a join, `Preload`, `selectinload`), never one per row.
2. **Every list has a limit,** and its filter columns an index in a migration.
3. **Upsert:** `clause.OnConflict` (GORM, all databases), `on_conflict_do_update` (SQLAlchemy on PostgreSQL and SQLite),
   `on_duplicate_key_update` (MySQL).
4. **One transaction per business operation** (`db.Transaction`, `session.begin()`), with no other I/O inside.
5. **Errors:** `gorm.ErrRecordNotFound`, or `session.get` returning nothing, becomes the application's `NotFound`; wrap
   the rest; driver text and SQL never reach a client.
6. **No lazy loading in async code** (SQLAlchemy): `expire_on_commit=False`, and load what you need up front.

## Adapter tests

The same tests run on in-memory SQLite, and on PostgreSQL when `POSTGRES_HOST` is set (apply the goose `Up` files
first). They cover create, get, a missing row, the upsert twice, a list by ids, a zero value that comes back, and a
rollback. Only a SQLite test may let the ORM create the table.
