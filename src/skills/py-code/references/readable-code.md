# Readable Python and SQL

`ruff format` and `ruff check` settle layout, names, line length, complexity (10), arguments (5), returns (6),
branches (12) and statements (40). Run both on every file you touch, and never compress code to save lines. This page
holds what they do not settle.

## Python

- **A condition has at most two operands.** More: one `if` per rule, each with its own error, or a named predicate.
- **At most three calls of a chain on one line.** Longer: parentheses with one call per line, or a name for the middle
  value.
- **At most three levels of nesting:** guard clauses, early `return`, `raise` or `continue`.
- **A comprehension has one `for` and at most one `if`.**
- **A blank line between steps:** validate, build, return.
- **A value with a meaning is a named constant**, declared once. No `cfg`, `tmp` or `res`; no shadowed builtin.
- **`try` wraps only the call that can fail.** A flag argument is keyword-only or an `Enum`.
- **A comment says why.** A line that needs one to be understood is split.

```python
is_expired = now > session.expires_at
is_revoked = session.revoked_at is not None

if is_expired or is_revoked:
    raise UnauthorizedError("session is not active")

names = (
    frame.filter(pl.col("active"))
    .select(pl.col("name").str.strip_chars())
    .unique()
    .to_series()
    .to_list()
)
```

## SQL

A query is a module-level constant next to the repository that uses it, one query each, exactly as `psql` would run
it:

```python
OPEN_ORDERS_SQL = """
SELECT
    o.id,
    o.symbol,
    SUM(f.qty * f.price) AS notional,
    COUNT(*) AS fill_count
FROM orders AS o
JOIN fills AS f ON f.order_id = o.id
WHERE o.status = 'open'
    AND o.created_at > now() - INTERVAL '1 day'
    AND f.qty > 0
GROUP BY o.id, o.symbol
HAVING COUNT(*) > 1
ORDER BY notional DESC
LIMIT 100
"""

UPSERT_ITEM_SQL = """
INSERT INTO items (id, name, created_at)
VALUES (%s, %s, %s)
ON CONFLICT (id) DO UPDATE
SET name = EXCLUDED.name
"""
```

1. Keywords in upper case, identifiers in lower `snake_case`. Always `AS` for an alias; with a `JOIN`, every column
   carries its table's alias.
2. Each clause starts a line, one selected column per line, indented 4, the comma at the end. Only a trivial statement
   stays on one line (`SELECT 1`).
3. `AND` and `OR` start the line, indented 4 under `WHERE`. Mixed ones get parentheses.
4. One `JOIN` per line with its `ON`. A CTE's name says its purpose (`WITH open_orders AS (`).
5. Values are `%s` parameters. Never an f-string, `%` formatting, or strings joined across lines.
6. **No `SELECT *`, and no conversion in the select list** (`value::float8`, `id::text`, `CAST`, `to_char`): select
   the raw column and convert in the row mapping (`str(row["id"])`, `Decimal`). Casting a *parameter* (`%s::uuid[]`)
   is fine.
7. Migration files in `schemas/` follow the same layout.
