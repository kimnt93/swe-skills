---
name: verify-create
description: "Prove that a whole project works: give a repo without checks its `make verify` and a skill that drives the app like a user, bring these up to date after features changed, or run the nightly sweep of main that files regressions."
metadata:
  group: process
  summary: "make verify and a skill that drives the app like a user: write them, keep them true, sweep main"
---

# Verify a project

A project needs one command that proves it works, and a skill that tells the next agent how to drive it like a user.

| The job | Do |
|---|---|
| the repository has no `make verify` or no verify skill | the steps below |
| features changed, or a run fails and looks like drift | [keep it true](references/keep-true.md) |
| the scheduled check of `main`, or after a burst of merges | [sweep](references/sweep.md): finds and files, fixes nothing |

Build both parts, and prove them once end to end.

## 1. Answer from the repo

- **Surface:** HTTP API (Go/Fiber, Litestar), Kafka consumer, batch or ML job, Rust service or
  library, web frontend. A repo can have several; start with the primary one.
- **Run:** the infra (`docker compose -f docker-compose.infra.local.yaml up -d --wait`, from
  `deployment-setup`), then the app: `go run ./cmd/api`, `uv run service serve`,
  `cargo run --release`, `pnpm dev` / `npm run dev`.
- **Doctor:** `GET /healthz` (the `api-contract` skill) for services; the dev server answering for frontends.
- **Drive:** HTTP against `/v1/...`; produce to and consume from the topics; read rows back; for
  ML, run the evaluation on the fixed split; for frontends, Playwright against the running app.
- **Evidence:** response bodies, rows, offsets, metrics, evaluation scores, screenshots and traces.

## 2. The lever: `make verify`

Copy [`assets/verify.mk`](assets/verify.mk) into the repo and `include verify.mk` from its Makefile.
The Makefile of the Go template includes it by itself as soon as the file is there: its own `verify` target then leaves
the lint (with the format check), the race tests, `structcheck` and `archcheck` to `verify.mk` and adds `go vet`, so each runs once.
Set `RUN`, `E2E`, `SERVICE`, `PORT`. Vendor the check scripts it calls into `tools/skills/` with the
same layout (`api-contract/scripts/`, `db-migrations/scripts/`, `go-code/scripts/structcheck/`,
`go-code/scripts/archcheck/`), so
CI runs what agents run. Per surface, `make verify` must include:

| Surface | Static | Live |
|---|---|---|
| Go/Fiber API | `golangci-lint`, `go test -race`, structcheck, archcheck (the layering), `audit_api.py`, `check_migrations.py` | e2e tests, `probe_api.py` |
| Python ML or data | `ruff check`, `lint-imports` (the layering), `pytest` | the evaluation on a fixed split, its metric against a floor |
| Rust | `cargo fmt --check`, `clippy -D warnings`, `cargo test` | the service probe or the bench smoke run |
| Frontend | `tsc --noEmit`, `eslint`, `vitest run` | `next build` or `vite build`, then `playwright test` |
| money-path | — | the `replay-test` checks (clean, duplicate, redelivery) |

Property tests of risky logic are ordinary tests of `make verify`, with a small number of cases, and so are the tests of its
[saved answers and runs](../logic-proof/references/manifest.md#saved-answers-and-runs): they compare the code with what the proved model
answered, without Lean or Java. Lean, TLA+ and planted faults run through the gate of the [logic-proof](../logic-proof/SKILL.md) skill, by hand or nightly, not as a required check.

CI's `verify` job (the `deployment-setup` workflow template) runs the same target; make it a
required check.

## 3. The verify skill

Write `.agents/skills/verify-<app>/SKILL.md` (frontmatter with `name: verify-<app>` and a
description naming the app and its surface) with sections: **Launch** (the exact command and how to
tell it is ready), **Doctor** (one read-only health check), **Drive** (real commands, routes and
selectors from this repo), **Evidence** (what to capture and where it survives cleanup), **Cleanup**
(stop only what you started). Seed the feature map: `features/README.md` plus one file per
user-facing feature (top 3–5), shaped like [feature-map](references/feature-map.md).

## 4. Prove it

Follow the generated skill once end to end: launch, doctor, drive one feature, capture evidence,
clean up, and confirm the evidence still exists. Then seed one bug and confirm `make verify` fails.
A verify skill that never ran is a draft.
