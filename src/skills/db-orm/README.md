# db-orm

You get database code with an ORM: GORM in Go or SQLAlchemy 2 in Python.
It stays inside one adapter, so the rest of the service does not depend on it.

**Use it when:** you ask for an ORM or the project already has one. Otherwise a service writes raw SQL, with `go-code` or `py-code`. The schema itself is changed with `db-migrations`.

**Ask for it like this:** "Use GORM for the orders repository in this service" or "Our SQLAlchemy list runs one query per customer, fix that", or run `/swe:db-orm`.

**In this folder:**
- `references/`: the rules for both, and a page for each language. `assets/go-gorm` and `assets/python-sqlalchemy`: tested adapters to start from.
