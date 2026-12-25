---
name: db-orm
description: "Use GORM (Go) or SQLAlchemy 2 (Python): only when the user asks for an ORM or the project already has one, else raw SQL. Adapters, upserts, transactions, zero values, N+1, tests on SQLite and PostgreSQL."
metadata:
  group: data
  summary: "GORM (Go) and SQLAlchemy 2 (Python) adapters behind the same port as raw SQL"
---

# ORM adapters (GORM, SQLAlchemy 2)

**Only when the user asks for an ORM, or the project already has one.** Otherwise a service writes raw SQL (the
`postgres` page of `go-code`, `py-code`, `rust-code`). Never a second data layer in a service, and never an ORM "to save
time".

| Language | ORM | Databases | Read | Tested adapter |
|---|---|---|---|---|
| Go | GORM v1.25 | PostgreSQL, MySQL, SQLite, SQL Server | [go-gorm](references/go-gorm.md) | `assets/go-gorm/` |
| Python | SQLAlchemy 2, async | PostgreSQL, MySQL, SQLite, SQL Server, Oracle | [py-sqlalchemy](references/py-sqlalchemy.md) | `assets/python-sqlalchemy/` |
| Rust | none: raw SQL | | | |

## How to work

1. **Read the project:** the port, where models live, how a transaction is opened, which database it runs. Follow it.
2. Read [orm-rules](references/orm-rules.md), then the page of the language.
3. **Start from the tested adapter:** the table `items` and the same port as the raw SQL adapter. Change `Item` for the
   domain type.
4. **A schema change is a goose file** (`db-migrations`), never `AutoMigrate` or `create_all` on a real database.
5. **Verify** on two databases: in-memory SQLite, and PostgreSQL when `POSTGRES_*` is set.

## Rules

- **The ORM lives only inside the adapter,** behind the same repository port and on the same table as raw SQL. Domain
  and application never import it; a row becomes a domain type at the edge.
- **Zero values are values.** Models have no pointers and no `omitempty`, over `NOT NULL DEFAULT` columns. GORM's struct
  `Updates` skips zero fields: update with a map.
- **No hidden queries:** one `IN` query per set, a limit on every list, one transaction per business operation with no
  Redis, Kafka or HTTP call inside it.
- **Raw SQL stays available** for a query the builder makes hard to read.
- **Settings** are the same `POSTGRES_*` from the config module, the password from `NAME` or `NAME_FILE`, no default,
  never in a log or an error.

## Verify

While you code, for the package or the test file you changed; for the whole project [once, in CI](../build-slot/SKILL.md#steps):

```bash
golangci-lint run ./... && go test -race ./...     # Go: SQLite always, PostgreSQL when POSTGRES_* is set
ruff check . && pytest -q                          # Python: the same
```
