---
name: db-migrations
description: "Write, review or run a PostgreSQL schema change: a new table, column, index or constraint, a backfill, a rename or drop without downtime. goose SQL files run by one job, safe patterns and a migration linter."
metadata:
  group: data
  summary: "PostgreSQL schema changes as goose SQL files, safe by default"
---

# Database migrations

**The schema is raw SQL files run by goose:** `schemas/NNNN_name.sql`, ordered, never edited once released, applied by a
one-shot job before the service rolls out. An ORM never owns the schema (`db-orm`); an ORM's own migration tool stays
only where the project already uses it.

## How to work

1. **Read the project:** `schemas/`, the numbering, how the job runs (`api migrate`, the goose binary,
   `migration_compose_file` in `deployment-setup`), and any other migration tool. Follow what exists.
2. **Pick the pattern** in [safe-changes](references/safe-changes.md) before you write the SQL: most mistakes are the
   pattern, not the syntax.
3. **Write the file** from `assets/templates/` with the rules below, and its Down.
4. **Change the model in the same change:** row struct, dataclass or entity, SQL constants, port, tests (the language
   skill's `postgres` page).
5. **Verify**, then report what ran. A migration that was never applied to a real PostgreSQL is not verified.

| The request | Read |
|---|---|
| a column, index, constraint, backfill, rename or drop; a large table; no downtime | [safe-changes](references/safe-changes.md) |
| the goose file format and commands, the job, running it from a service | [goose](references/goose.md) |
| Alembic, `sea-orm-migration`, "the ORM creates the tables" | [orm-tools](references/orm-tools.md) |

## Rules

- **File:** `schemas/NNNN_snake_case.sql`, four digits without a gap from `0001`; `-- +goose Up`, then a working
  `-- +goose Down` or `-- irreversible: reason`.
- **Never edit a released file:** one that is merged, deployed or applied anywhere shared. Fix a bad migration with a
  new one.
- **A new column is `NOT NULL DEFAULT ...`,** or nullable, backfilled and then tightened. An index on an existing table
  is `CREATE INDEX CONCURRENTLY` in a `-- +goose NO TRANSACTION` file. A rename or drop takes two releases (expand and
  contract), and a destructive step says `-- destructive: reason`.
- **One job runs them,** once per deploy, before the services that need them: never every replica, never a service's
  entrypoint.
- **Layout:** the SQL rules of the language skills' `readable-code` page.
- **Secrets:** the job reads `POSTGRES_*` (`POSTGRES_PASSWORD` or `_FILE`). The DSN is never logged or committed.
- **Test on a disposable PostgreSQL** (`up`, `down`, `up`), never on shared data.

## Verify

In commands, `<this skill>` is the folder of this `SKILL.md`.

```bash
python3 <this skill>/scripts/check_migrations.py schemas              # naming, Up/Down, concurrent indexes, NOT NULL defaults, layout
goose -dir schemas postgres "$DSN" up && goose -dir schemas postgres "$DSN" down && goose -dir schemas postgres "$DSN" up
python3 <this skill>/scripts/check_migrations.py --self-test          # prove the checker itself works
```

`DSN` points at a disposable database (`docker compose -f docker-compose.infra.local.yaml up -d postgres`). The
templates in `assets/templates/` pass the linter and were applied, rolled back and re-applied on PostgreSQL 17 (the
batched backfill with 12,000 rows).
