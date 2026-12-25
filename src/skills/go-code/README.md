# go-code

You get Go code in one house style: Fiber v3 for the API, raw SQL, plain structs and clear layers.
A new service starts from a tested template.

**Use it when:** you write, change, review or test Go, or start a new HTTP API, service or worker. The rules for an API's routes, docs and health page are in `api-contract`; code that Go cannot make fast enough goes to `rust-code`.

**Ask for it like this:** "Add an endpoint to our Go service that cancels an open order" or "Start a new Go service that reads orders from Kafka and saves them in Postgres", or run `/swe:go-code`.

**In this folder:**
- `scripts/archcheck`: fails an import that crosses the layers of the service.
- `scripts/structcheck`: fails a data struct with a pointer field or an omitempty tag.
- `references/`: layout, libraries, API, databases, Kafka, S3, tests and refactoring. `assets/template` is the service to start from, `assets/env` has the example settings.
