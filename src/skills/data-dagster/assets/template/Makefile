.PHONY: verify lint test validate dev
verify: lint test
lint:
	uv run ruff format --check src tests
	uv run ruff check src tests
test:
	uv run pytest
# Both need .env. The home is a scratch folder: without one Dagster takes dagster.yaml from here, and that needs its
# PostgreSQL. `-d src` because the project is not installed.
validate:
	DAGSTER_HOME=$$(mktemp -d) uv run dagster definitions validate -d src -m dag.definitions
dev:
	DAGSTER_HOME=$$(mktemp -d) uv run dagster dev -d src -m dag.definitions
