# Readable Go and SQL

`golangci-lint fmt` settles the layout, and `golangci-lint run` fails names, missing doc comments, a line over 100
columns (`lll`, a tab counts as 4), a function over 60 lines or 40 statements (`funlen`) and deep nesting (`nestif`, 4).
Run both on every file you touch, and never compress code to save lines. This page holds what they do not settle.

## Go

- **A condition has at most two operands.** More: one `if` per rule, each with its own error, or a named predicate
  (`isValidIdentity(c) bool`).
- **At most three calls of a chain on one line.** Longer: one call per line (the dot ends the line), or a name for the
  middle value.
- **`gofmt` never wraps a long line: you do.** Break after the opening bracket, one item per line, a trailing comma. A
  struct literal with more than two fields has one field per line.
- **At most four parameters besides `ctx`;** then take a struct. No bare boolean arguments (`f(true, false)`): use a typed
  option.
- **At most three levels of nesting:** early `return` or `continue`. An `else if` ladder is a `switch`.
- **A blank line between steps:** validate, build, return.
- **A value with a meaning is a named `const`,** declared once. No `cfg`, `tmp` or `res`; one letter only for a loop
  index or a receiver.
- **A closure over ten lines is a method.** No `any` between layers.
- **A comment says why.** A line that needs one to be understood is split.

```go
isExpired := now.After(session.ExpiresAt)
isRevoked := !session.RevokedAt.IsZero()

if isExpired || isRevoked {
	return ErrUnauthorized
}

switch {
case order.Quantity <= 0:
	return ErrInvalidQuantity
case order.Price <= 0:
	return ErrInvalidPrice
default:
	return nil
}
```

## SQL

A query is a named `const` next to the method that runs it, one query each, exactly as `psql` would run it:

```go
const sqlOpenOrders = `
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
`

const sqlUpsertItem = `
INSERT INTO items (id, name, created_at)
VALUES (?id, ?name, ?created_at)
ON CONFLICT (id) DO UPDATE
SET name = EXCLUDED.name
`
```

1. Keywords in upper case, identifiers in lower `snake_case`. Always `AS` for an alias; with a `JOIN`, every column
   carries its table's alias.
2. Each clause starts a line, one selected column per line, indented 4, the comma at the end. Only a trivial statement
   stays on one line (`SELECT 1`).
3. `AND` and `OR` start the line, indented 4 under `WHERE`. Mixed ones get parentheses.
4. One `JOIN` per line with its `ON`. A subquery or CTE is an indented block; a CTE's name says its purpose
   (`WITH open_orders AS (`).
5. Values are `?` or `?field` placeholders (go-pg). Never concatenate input into SQL. A SQL comment (`--`) stands above
   its clause.
6. **No `SELECT *`, and no conversion in the select list** (`value::float8`, `id::text`, `CAST`, `to_char`): select the
   raw column, and the `pg`-tagged row struct converts it (`uuid` into `string`, `numeric` into a decimal type).
7. Migration files in `schemas/` follow the same layout.
