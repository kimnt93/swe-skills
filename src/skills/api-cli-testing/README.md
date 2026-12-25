# api-cli-testing

You get an HTTP API or a command-line tool tested from outside: pass or fail per function, with what went in, what came back and how long it took.
No code is changed, and bugs come back ready to file.

**Use it when:** you want to know whether an API or a command works for its callers. For a web app use `web-testing`, for unit tests `tdd`, for a whole test run with a report `playbook-test`.

**Ask for it like this:** "Smoke-test the orders API on staging, with wrong inputs too" or "Check that our export command gives the right output and exit codes", or run `/swe:api-cli-testing`.

**In this folder:**
- `scripts/io_test.py`: runs a test plan, records every answer with its time and writes the report.
- `references/plan.md`: how to write the plan. `assets/example-plan.json`: an example of one.
