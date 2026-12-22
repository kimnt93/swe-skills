# Skills

68 skills in 6 groups. Name one as `/swe:<skill>` in Claude Code, `$swe:<skill>` in Codex,
`/skill:<skill>` in omp, `swe-<skill>` elsewhere; the entry point is `swe`.

Written by `make docs` from each skill's `metadata.summary`: change it there, not here.

## Start here

| Skill | What it does |
|---|---|
| [playbook-build](../src/skills/playbook-build/SKILL.md) | Build (the default): issue, architect plan, package PRs, reviewer fixes and passes, CTO merges |
| [playbook-design](../src/skills/playbook-design/SKILL.md) | Design first: a design PR on mock data, iterated with the owner until accepted, then build |
| [playbook-plan](../src/skills/playbook-plan/SKILL.md) | Plan only: CTO card, architect analysis comment, back to the CTO to accept, then stop |
| [playbook-quick](../src/skills/playbook-quick/SKILL.md) | Quick, only when named: CTO issues, developer PRs, CTO merges on mechanical checks only; no review |
| [playbook-refactor-plan](../src/skills/playbook-refactor-plan/SKILL.md) | Refactoring plan only: the architect writes the issues, the CTO/CEO posts them unchanged |
| [playbook-review](../src/skills/playbook-review/SKILL.md) | Review: read a PR and post one verdict comment; nothing is changed or merged |
| [playbook-security](../src/skills/playbook-security/SKILL.md) | Security audit only: proven findings, outbound paths and issues ready to file, nothing changed |
| [playbook-ship](../src/skills/playbook-ship/SKILL.md) | Ship: review a PR, fix and re-review (3 rounds), merge it and close its issue, or stop |
| [playbook-solo](../src/skills/playbook-solo/SKILL.md) | Solo, only when named: one agent, from problems to merged PRs; self-checked, no review |
| [playbook-test](../src/skills/playbook-test/SKILL.md) | Testing only: use the software as a user, report pass or fail per function with evidence |
| [swe](../src/skills/router/SKILL.md) | Entry point: picks language and playbook, delegates by table row, ends only on make verify |

## Process and proof

| Skill | What it does |
|---|---|
| [api-cli-testing](../src/skills/api-cli-testing/SKILL.md) | Test an API or CLI as its caller: real inputs, observed outputs, pass or fail with evidence |
| [architect](../src/skills/architect/SKILL.md) | Sketch types and module shape twice, pick one, then implement against it |
| [blast-radius](../src/skills/blast-radius/SKILL.md) | Find what a change could break elsewhere, and prove why it is safe |
| [bot-orchestration](../src/skills/bot-orchestration/SKILL.md) | Bots delegate to bots and run their own agents; agents report only to their bot |
| [build-slot](../src/skills/build-slot/SKILL.md) | Limit concurrent heavy builds of any language on a shared machine: swe-build-slot <command> |
| [changelog](../src/skills/changelog/SKILL.md) | Change logs: a CHANGELOG.md entry in every PR that changes behaviour, and the release steps |
| [ci-fixer](../src/skills/ci-fixer/SKILL.md) | CI fixer: reproduce a red check locally, fix the cause in the card's files, never weaken the check |
| [correct](../src/skills/correct/SKILL.md) | Make a repeated agent mistake impossible with a check, not a sentence |
| [delegate](../src/skills/delegate/SKILL.md) | One task to one Orca worker, on a row of the team's agent table; check before landing |
| [design-handoff](../src/skills/design-handoff/SKILL.md) | The design PR: every state at 3 widths in CI, a check that fails gaps, notes for porting it |
| [deslop](../src/skills/deslop/SKILL.md) | Clean a diff before review: debug output, dead code, noisy comments |
| [developer](../src/skills/developer/SKILL.md) | Developer: one card in one worktree, test first, verify on the head, push and open the PR |
| [docs-sync](../src/skills/docs-sync/SKILL.md) | Docs sync: compare a change with docs/, update the README index and references, hand back |
| [documenter](../src/skills/documenter/SKILL.md) | Documenter: update docs true to the code, check every command and path, open the PR |
| [github](../src/skills/github/SKILL.md) | Branch, commit, PR, issue, review and merge the one way, with a check after each step |
| [how](../src/skills/how/SKILL.md) | Explain how a part of the codebase works, with file:line evidence |
| [intake](../src/skills/intake/SKILL.md) | Intake: turn chat feedback into one clear goal per project, deduped and risk-classified |
| [integrator](../src/skills/integrator/SKILL.md) | Integrator: rebase a PR on main, resolve conflicts only in its own files, re-verify, re-review |
| [interrogate](../src/skills/interrogate/SKILL.md) | Adversarial review where only findings proven by a run survive |
| [ketchup](../src/skills/ketchup/SKILL.md) | Plain-words catch-up on what changed and what waits on you |
| [logic-proof](../src/skills/logic-proof/SKILL.md) | State the rules of risky logic, prove them on the real code, report in one section |
| [manager](../src/skills/manager/SKILL.md) | Manager: pick the playbook (build by default), orchestrate only, delegate by role, verify, report |
| [mobile-build](../src/skills/mobile-build/SKILL.md) | Build a mobile app and run it on your own Android emulator or iOS simulator (Mac over SSH) |
| [mobile-testing](../src/skills/mobile-testing/SKILL.md) | Test a phone or tablet app as a user: real taps, a video per tap, pass or fail with evidence |
| [planner](../src/skills/planner/SKILL.md) | Planner: split a goal into PR-sized cards with disjoint files, risk and difficulty, for the plan |
| [principles](../src/skills/principles/SKILL.md) | 23 engineering principles; the router opens the ones that apply (money-path, idempotency, ...) |
| [project](../src/skills/project/SKILL.md) | Run a project's docs, GitHub repo setup, backlog and status |
| [reflect](../src/skills/reflect/SKILL.md) | Turn a long task's lessons into approved skill edits or new checks |
| [replay-test](../src/skills/replay-test/SKILL.md) | Prove money-path code on a recorded day, with duplicate and redelivery runs |
| [reviewer](../src/skills/reviewer/SKILL.md) | Reviewer: one SHA, correctness and security, proven findings; fixes only in build and ship |
| [security-review](../src/skills/security-review/SKILL.md) | Security check of every PR: proven findings block, and no data leaves unless the issue asks |
| [tdd](../src/skills/tdd/SKILL.md) | Failing test first, then the smallest change that makes it pass |
| [verifier](../src/skills/verifier/SKILL.md) | Verifier: run the real app against the feature map, file regressions, list findings; edits nothing |
| [verify-create](../src/skills/verify-create/SKILL.md) | Give a project make verify and a verify skill that drives it like a user |
| [verify-maintain](../src/skills/verify-maintain/SKILL.md) | Keep the verify skill and its feature map true as the app changes |
| [web-testing](../src/skills/web-testing/SKILL.md) | Test a web app as a user: real clicks, screenshots, a video per click, pass or fail with evidence |
| [why](../src/skills/why/SKILL.md) | Find the history and reasons behind code before changing or removing it |
| [work-package](../src/skills/work-package/SKILL.md) | Package branch, commits and PR text, and the one linter and label catalog |
| [write-comment](../src/skills/write-comment/SKILL.md) | Comment on an issue or PR: plan, decision, status, verdict, fix, merge; signed and linted |
| [write-issue](../src/skills/write-issue/SKILL.md) | Create an issue: kind, catalog labels, priority, difficulty, body sections, signature, lint |

## Languages

| Skill | What it does |
|---|---|
| [go-code](../src/skills/go-code/SKILL.md) | Default for APIs, services and Kafka consumers: Go with Fiber v3, Postgres, Redis, S3 |
| [mobile-code](../src/skills/mobile-code/SKILL.md) | Phone and tablet apps: Expo (React Native) + TypeScript, with a tested template |
| [mock-data](../src/skills/mock-data/SKILL.md) | Seeded, typed mock data: the API contract, a mock API, realtime simulators, edge-case sets |
| [py-code](../src/skills/py-code/SKILL.md) | ML and data in Python: polars, msgspec, and Litestar to serve a model |
| [rust-code](../src/skills/rust-code/SKILL.md) | Performance: hot paths, Rust cores for Python via PyO3, low-latency services |
| [ts-code](../src/skills/ts-code/SKILL.md) | Frontends: Next.js (App Router) or Vite + React + TypeScript, with tested templates |
| [ui-design](../src/skills/ui-design/SKILL.md) | Design by writing it: a Vite + React app on mock data, tokens first, every state at every width |

## Data

| Skill | What it does |
|---|---|
| [data-dagster](../src/skills/data-dagster/SKILL.md) | Dagster DAGs: assets, checks, schedules, template, dagster_* OTel metrics, dashboard |
| [data-pathway](../src/skills/data-pathway/SKILL.md) | Realtime Pathway pipelines: Kafka in/out, windows, template, OTel metrics, dashboard |
| [db-migrations](../src/skills/db-migrations/SKILL.md) | PostgreSQL schema changes as goose SQL files, safe by default |
| [db-orm](../src/skills/db-orm/SKILL.md) | GORM (Go) and SQLAlchemy 2 (Python) adapters behind the same port as raw SQL |

## API and deployment

| Skill | What it does |
|---|---|
| [api-contract](../src/skills/api-contract/SKILL.md) | One shape for every HTTP API: /v1, /docs, one /healthz, port 3000, internal token |
| [deployment-setup](../src/skills/deployment-setup/SKILL.md) | Dockerfile, Swarm and local compose, Traefik labels, secrets and CI callers |
| [orca-cli](../src/skills/orca-cli/SKILL.md) | Operate Orca worktrees, terminals, automations, and embedded browser via orca CLI |

## Observability

| Skill | What it does |
|---|---|
| [service-errors](../src/skills/service-errors/SKILL.md) | Unexpected errors to Sentry or GlitchTip, with nothing private leaving |
| [service-logging](../src/skills/service-logging/SKILL.md) | One JSON log format in Go, Python, TypeScript and Rust, checked by logcheck |
| [service-tracing](../src/skills/service-tracing/SKILL.md) | OpenTelemetry tracing: service dependencies by default, span detail on request |
