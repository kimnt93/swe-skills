# Skills in detail

[../skills.md](../skills.md) is the quick reference (generated). These pages explain each skill: what it is,
when to use it, what to say, what happens, what you get, and its files.

| Page | Covers |
|---|---|
| [router.md](router.md) | `/swe` and its engineering methods (bug-fix, feature, refactoring, migration, perf-issue, ...), plus the ten playbooks |
| [process.md](process.md) | how, why, architect, principles, tdd, deslop, blast-radius, interrogate, security-review, verify-create, verify-maintain, replay-test, logic-proof, correct, ketchup, reflect, github, project, design-handoff |
| [languages.md](languages.md) | go-code, py-code, rust-code, ts-code, ui-design, mock-data |
| [data-platform.md](data-platform.md) | db-migrations, db-orm, api-contract, deployment-setup |
| [observability.md](observability.md) | service-logging, service-tracing, service-errors |
| [principles.md](principles.md) | the 23 principles, one paragraph each |

## Skills

<!-- skills:start -->
68 skills in 6 groups. Click a skill for its detail.

### Start here

| Skill | Description |
|---|---|
| [playbook-build](router.md#playbook-build) | Build (the default): issue, architect plan, package PRs, reviewer fixes and passes, CTO merges |
| [playbook-design](router.md#playbook-design) | Design first: a design PR on mock data, iterated with the owner until accepted, then build |
| [playbook-plan](router.md#playbook-plan) | Plan only: CTO card, architect analysis comment, back to the CTO to accept, then stop |
| [playbook-quick](router.md#playbook-quick) | Quick, only when named: CTO issues, developer PRs, CTO merges on mechanical checks only; no review |
| [playbook-refactor-plan](router.md#playbook-refactor-plan) | Refactoring plan only: the architect writes the issues, the CTO/CEO posts them unchanged |
| [playbook-review](router.md#playbook-review) | Review: read a PR and post one verdict comment; nothing is changed or merged |
| [playbook-security](router.md#playbook-security) | Security audit only: proven findings, outbound paths and issues ready to file, nothing changed |
| [playbook-ship](router.md#playbook-ship) | Ship: review a PR, fix and re-review (3 rounds), merge it and close its issue, or stop |
| [playbook-solo](router.md#playbook-solo) | Solo, only when named: one agent, from problems to merged PRs; self-checked, no review |
| [playbook-test](router.md#playbook-test) | Testing only: use the software as a user, report pass or fail per function with evidence |
| [swe](router.md#router) | Entry point: picks language and playbook, delegates by table row, ends only on make verify |

### Process and proof

| Skill | Description |
|---|---|
| [api-cli-testing](process.md#api-cli-testing) | Test an API or CLI as its caller: real inputs, observed outputs, pass or fail with evidence |
| [architect](process.md#architect) | Sketch types and module shape twice, pick one, then implement against it |
| [blast-radius](process.md#blast-radius) | Find what a change could break elsewhere, and prove why it is safe |
| [bot-orchestration](process.md#bot-orchestration) | Bots delegate to bots and run their own agents; agents report only to their bot |
| [build-slot](process.md#build-slot) | Limit concurrent heavy builds of any language on a shared machine: @PLUGIN@-build-slot <command> |
| [changelog](process.md#changelog) | Change logs: a CHANGELOG.md entry in every PR that changes behaviour, and the release steps |
| [ci-fixer](process.md#ci-fixer) | CI fixer: reproduce a red check locally, fix the cause in the card's files, never weaken the check |
| [correct](process.md#correct) | Make a repeated agent mistake impossible with a check, not a sentence |
| [delegate](process.md#delegate) | One task to one Orca worker, on a row of the team's agent table; check before landing |
| [design-handoff](process.md#design-handoff) | The design PR: every state at 3 widths in CI, a check that fails gaps, notes for porting it |
| [deslop](process.md#deslop) | Clean a diff before review: debug output, dead code, noisy comments |
| [developer](process.md#developer) | Developer: one card in one worktree, test first, verify on the head, push and open the PR |
| [docs-sync](process.md#docs-sync) | Docs sync: compare a change with docs/, update the README index and references, hand back |
| [documenter](process.md#documenter) | Documenter: update docs true to the code, check every command and path, open the PR |
| [github](process.md#github) | Branch, commit, PR, issue, review and merge the one way, with a check after each step |
| [how](process.md#how) | Explain how a part of the codebase works, with file:line evidence |
| [intake](process.md#intake) | Intake: turn chat feedback into one clear goal per project, deduped and risk-classified |
| [integrator](process.md#integrator) | Integrator: rebase a PR on main, resolve conflicts only in its own files, re-verify, re-review |
| [interrogate](process.md#interrogate) | Adversarial review where only findings proven by a run survive |
| [ketchup](process.md#ketchup) | Plain-words catch-up on what changed and what waits on you |
| [logic-proof](process.md#logic-proof) | State the rules of risky logic, prove them on the real code, report in one section |
| [manager](process.md#manager) | Manager: pick the playbook (build by default), orchestrate only, delegate by role, verify, report |
| [mobile-build](process.md#mobile-build) | Build a mobile app and run it on your own Android emulator or iOS simulator (Mac over SSH) |
| [mobile-testing](process.md#mobile-testing) | Test a phone or tablet app as a user: real taps, a video per tap, pass or fail with evidence |
| [planner](process.md#planner) | Planner: split a goal into PR-sized cards with disjoint files, risk and difficulty, for the plan |
| [principles](process.md#principles) | 23 engineering principles; the router opens the ones that apply (money-path, idempotency, ...) |
| [project](process.md#project) | Run a project's docs, GitHub repo setup, backlog and status |
| [reflect](process.md#reflect) | Turn a long task's lessons into approved skill edits or new checks |
| [replay-test](process.md#replay-test) | Prove money-path code on a recorded day, with duplicate and redelivery runs |
| [reviewer](process.md#reviewer) | Reviewer: one SHA, correctness and security, proven findings; fixes only in build and ship |
| [security-review](process.md#security-review) | Security check of every PR: proven findings block, and no data leaves unless the issue asks |
| [tdd](process.md#tdd) | Failing test first, then the smallest change that makes it pass |
| [verifier](process.md#verifier) | Verifier: run the real app against the feature map, file regressions, list findings; edits nothing |
| [verify-create](process.md#verify-create) | Give a project make verify and a verify skill that drives it like a user |
| [verify-maintain](process.md#verify-maintain) | Keep the verify skill and its feature map true as the app changes |
| [web-testing](process.md#web-testing) | Test a web app as a user: real clicks, screenshots, a video per click, pass or fail with evidence |
| [why](process.md#why) | Find the history and reasons behind code before changing or removing it |
| [work-package](process.md#work-package) | Package branch, commits and PR text, and the one linter and label catalog |
| [write-comment](process.md#write-comment) | Comment on an issue or PR: plan, decision, status, verdict, fix, merge; signed and linted |
| [write-issue](process.md#write-issue) | Create an issue: kind, catalog labels, priority, difficulty, body sections, signature, lint |

### Languages

| Skill | Description |
|---|---|
| [go-code](languages.md#go-code) | Default for APIs, services and Kafka consumers: Go with Fiber v3, Postgres, Redis, S3 |
| [mobile-code](languages.md#mobile-code) | Phone and tablet apps: Expo (React Native) + TypeScript, with a tested template |
| [mock-data](languages.md#mock-data) | Seeded, typed mock data: the API contract, a mock API, realtime simulators, edge-case sets |
| [py-code](languages.md#py-code) | ML and data in Python: polars, msgspec, and Litestar to serve a model |
| [rust-code](languages.md#rust-code) | Performance: hot paths, Rust cores for Python via PyO3, low-latency services |
| [ts-code](languages.md#ts-code) | Frontends: Next.js (App Router) or Vite + React + TypeScript, with tested templates |
| [ui-design](languages.md#ui-design) | Design by writing it: a Vite + React app on mock data, tokens first, every state at every width |

### Data

| Skill | Description |
|---|---|
| [data-dagster](data-platform.md#data-dagster) | Dagster DAGs: assets, checks, schedules, template, dagster_* OTel metrics, dashboard |
| [data-pathway](data-platform.md#data-pathway) | Realtime Pathway pipelines: Kafka in/out, windows, template, OTel metrics, dashboard |
| [db-migrations](data-platform.md#db-migrations) | PostgreSQL schema changes as goose SQL files, safe by default |
| [db-orm](data-platform.md#db-orm) | GORM (Go) and SQLAlchemy 2 (Python) adapters behind the same port as raw SQL |

### API and deployment

| Skill | Description |
|---|---|
| [api-contract](data-platform.md#api-contract) | One shape for every HTTP API: /v1, /docs, one /healthz, port 3000, internal token |
| [deployment-setup](data-platform.md#deployment-setup) | Dockerfile, Swarm and local compose, Traefik labels, secrets and CI callers |
| [orca-cli](data-platform.md#orca-cli) | Operate Orca worktrees, terminals, automations, and embedded browser via orca CLI |

### Observability

| Skill | Description |
|---|---|
| [service-errors](observability.md#service-errors) | Unexpected errors to Sentry or GlitchTip, with nothing private leaving |
| [service-logging](observability.md#service-logging) | One JSON log format in Go, Python, TypeScript and Rust, checked by logcheck |
| [service-tracing](observability.md#service-tracing) | OpenTelemetry tracing: service dependencies by default, span detail on request |
<!-- skills:end -->

## Which skill for which situation

| Situation | Start with | Then |
|---|---|---|
| I do not know where to start | `/swe <task>` | the router picks |
| a bug | `/swe fix: ...` (bug-fix) | `tdd`, `interrogate` before shipping |
| a new endpoint or consumer | `/swe add ...` (feature) | `architect`, `go-code`, `api-contract`, `db-migrations` |
| a new page | `/swe add a page ...` | `ts-code`, `api-contract` |
| a model | `/swe train ...` | `py-code` (`ml`), explain-the-number |
| something is slow | `/swe ... is slow` (perf-issue) | profiling, explain-the-number, maybe `rust-code` |
| orders, fills, positions, fees, P&L | any task, `money-path` applies | `logic-proof`, `replay-test`, `interrogate`, never auto-merged |
| amounts, limits, state changes, retries, duplicates, permissions | any task | `logic-proof`: the rules first; its report in the PR, no merge condition |
| a schema change | `/swe:db-migrations` | `check_migrations.py`, expand then contract |
| production is wrong | `/swe ... errors spiking` (incident) | `service-errors`, `service-logging`, `service-tracing` |
| a PR needs to be opened or fixed | `/swe:github` | `pr_lint.py`, babysit |
| a repo without `make verify` | `/swe:verify-create` | `verify-maintain` later |
| the agent keeps making the same mistake | `/swe:correct` | `reflect` |
| what happened while I was away | `/swe:ketchup` | |
| a new project to manage | `/swe:project` | `github`, `architect` |

## How the skills fit together

```text
                      /swe  (router)
        language ─► playbook ─► principles ─► agents by table row ─► make verify
           │            │
           │            ├─ bug-fix ──► tdd ──► (root cause) ──► interrogate ──► github (PR)
           │            ├─ feature ──► how ─► architect ─► domain skill ─► verify-create's lever
           │            ├─ migration ► db-migrations ─► check_migrations.py ─► expand, migrate, contract
           │            └─ perf ─────► profiling ─► explain-the-number ─► hillclimb ─► (rust-code)
           │
   go-code | py-code | rust-code | ts-code ──► api-contract, db-*, deployment-setup, service-* (templates)
                                                      │
              checks that fail on a breach: structcheck, archcheck, lint-imports, ruff bans, pr_lint,
              check_migrations, audit_api / probe_api, replay.py  (all run by make verify or the PR flow)
```

## Conventions every skill follows

- A short `SKILL.md` router, one topic per file in `references/`, tested files in `assets/` and `scripts/`.
- A skill names a *row* of the agent table (`simple`, `medium`, `hard`, `planner/architect`), never a harness or a
  model; only the team's own copy of the table does. Rows may be the same.
- A claim carries its evidence or a label (measured, inferred, guess); "done" means `make verify` passed.
- Anything a skill ships that runs has a test (a `--self-test`, a Go test, or a case in `tests/`).
