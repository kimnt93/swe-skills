---
name: tdd
description: "Fix a bug or add behaviour with a failing test first, or write a regression test, in Go, Python, Rust or TypeScript. Which test level and command to use in this stack, and what to do when a red test cannot be shown."
metadata:
  group: process
  summary: "Failing test first, then the smallest change that makes it pass"
---

# TDD

The test is the proof that the bug existed and is gone, so it must have failed first.

1. **Pick the cheapest real level** that shows the behaviour:

   | Language | Unit | Integration (real infra from the local compose) |
   |---|---|---|
   | Go | table test in `*_test.go`, `go test ./...` | `go test -tags integration ./internal/e2e/...` |
   | Python | `pytest` (`parametrize` for cases) | `pytest -m integration` against the compose PostgreSQL / Redis / Kafka |
   | Rust | `#[test]`, `proptest` for properties | `cargo test -p svc-infra --features kafka -- --ignored --test-threads=1` (the template's live tests) |
   | TypeScript | Vitest + Testing Library | Playwright against the production build |

   Risky logic (amounts, limits, state changes, retries, permissions): the first tests are the rules, as property tests
   ([logic-proof](../logic-proof/SKILL.md)).
2. **Write the test from the caller's view** (the **test-behavior-not-implementation** principle):
   the HTTP response, the use case's result, the row written, the rendered text. No mocks of your own
   adapters.
3. **Run it and see it fail for the right reason,** not for a typo or its setup. Paste the failure.
4. **Make the smallest change** that turns it green and run the tests of what you changed
   (`go test -race ./internal/application/...`, `pytest tests/test_items_api.py`, `cargo test -p svc-core --lib`,
   `vitest run src/orders`), then clean up with them green. The whole suite runs
   [once, in CI](../build-slot/SKILL.md#steps).
5. If you could not show red first (the bug needs production data, a race you can't trigger), say
   why and name the closest check you used instead (a replay, a property test, a log query).
