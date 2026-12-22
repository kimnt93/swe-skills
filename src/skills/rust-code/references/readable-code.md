# Readable Rust and SQL

`cargo fmt` settles the layout at 100 columns, and clippy fails a function over 60 lines, too many branches or too many
arguments (limits in `clippy.toml`). Run both on every file you touch, and never compress code to save lines. This page
holds what they do not settle.

## Rust

- **A condition has at most two operands.** More: one `if` per rule, each with its own error, or a named predicate
  (`fn is_valid_identity(..) -> bool`).
- **At most three calls of a chain on one line.** Longer: one call per line, or a `let` for the middle value.
- **At most three levels of nesting:** a guard clause, `?`, `let ... else`, `continue`. No `match` inside a `match`.
- **At most five parameters;** then take a struct. No bare boolean arguments (`f(true, false)`): use an enum.
- **A blank line between steps:** validate, build, return.
- **A value with a meaning is a named `const`,** declared once. No `cfg`, `tmp` or `res`; one letter only in a tiny
  closure (`|x| x.id`).
- **A closure over five lines is a function.**
- **A comment says why.** A line that needs one to be understood is split.

```rust
let Some(token) = headers.get("authorization") else {
    return Err(Error::Unauthorized);
};

let is_expired = now > session.expires_at;
let is_revoked = session.revoked_at.is_some();

if is_expired || is_revoked {
    return Err(Error::Unauthorized);
}
```

## SQL

A query is a named `const` next to the function that runs it, one query each:

```rust
const OPEN_ORDERS: &str = "
    SELECT
        o.id,
        o.symbol,
        SUM(l.qty * l.price) AS total,
        COUNT(*) AS line_count
    FROM orders AS o
    JOIN order_lines AS l ON l.order_id = o.id
    WHERE o.status = 'open'
        AND o.created_at > now() - INTERVAL '1 day'
        AND l.qty > 0
    GROUP BY o.id, o.symbol
    HAVING COUNT(*) > 1
    ORDER BY total DESC
    LIMIT 100
";

const UPSERT_ITEM: &str = "
    INSERT INTO items (id, name, created_at)
    VALUES ($1, $2, $3)
    ON CONFLICT (id) DO UPDATE
    SET name = EXCLUDED.name
";
```

1. Keywords in upper case, identifiers in lower `snake_case`. Always `AS` for an alias; with a `JOIN`, every column
   carries its table's alias.
2. Each clause starts a line, one selected column per line, indented 4, the comma at the end. Only a trivial statement
   stays on one line (`SELECT 1`).
3. `AND` and `OR` start the line, indented 4 under `WHERE`. Mixed ones get parentheses.
4. One `JOIN` per line with its `ON`. A subquery or CTE is an indented block; a CTE's name says its purpose
   (`WITH open_orders AS (`).
5. Values are `$1`, `$2` parameters. Never `format!` input into SQL. A SQL comment (`--`) stands above its clause.
6. **No `SELECT *`, and no conversion in the select list** (`value::float8`, `id::text`, `CAST`, `to_char`): select the
   raw column and convert in Rust (`row.get::<_, Uuid>(0)`, a `From` impl, `time::OffsetDateTime`).
7. Migration files in `schemas/` follow the same layout.
