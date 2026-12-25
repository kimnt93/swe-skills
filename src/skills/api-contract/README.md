# api-contract

You get one shape for every HTTP API: routes under `/v1`, docs at `/docs`, one health page, port 3000 and a token for internal calls.

**Use it when:** you add or change an HTTP API, or want to bring an older one into this shape. The code comes from the language skill, such as `go-code`; to test what the API answers use `api-cli-testing`.

**Ask for it like this:** "Check whether our orders API follows the API contract" or "Add a version 2 to this API beside version 1", or run `/swe:api-contract`.

**In this folder:**
- `scripts/audit_api.py`: reads the files of a service and lists what breaks the contract; the service need not run.
- `scripts/probe_api.py`: calls a running service and checks its answers.
- `references/`: addresses and versions, health page, internal calls, docs page, moving an old API. `assets/`: schemas and examples of the health and internal answers, and a TypeScript template.
