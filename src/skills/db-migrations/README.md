# db-migrations

You get changes to a PostgreSQL schema as numbered SQL files, which one job applies before the service that needs them.
The patterns are made for tables in use, and a checker finds the usual mistakes.

**Use it when:** a table, column, index or constraint is added, changed or dropped, or old rows have to be filled in. For the code that reads and writes the data use the language skill, such as `go-code`, or `db-orm` when the project has an ORM.

**Ask for it like this:** "Add a status column to the orders table without downtime" or "Check whether this migration is safe to run", or run `/swe:db-migrations`.

**In this folder:**
- `scripts/check_migrations.py`: checks the names, the order, the way back, indexes, defaults and layout of the SQL files.
- `references/`: safe patterns for each kind of change, the goose tool, and the migration tools of ORMs. `assets/templates`: four example files.
