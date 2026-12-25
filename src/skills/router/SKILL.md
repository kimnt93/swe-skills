---
name: router
description: "Start here for an engineering task that names no skill: a feature, a bug, a refactor, slow code, an incident, a question. Picks the language, the playbook and the skills to load. With no request, lists the plugin."
metadata:
  group: start
  summary: "Entry point: picks language and playbook, delegates by table row, ends only on make verify"
---

# @PLUGIN@

The router. You run the playbook in this chat; subagents do bounded pieces.
With no request: print the [skills in this plugin](#skills-in-this-plugin) table and stop.

## Which language

Follow what an existing repo already uses. For new code, pick by the job:

| The job | Language | Skill |
|---|---|---|
| an HTTP API, a service, a Kafka consumer or producer, a worker | **Go, Fiber v3** (the default) | `go-code` |
| ML: training, evaluation, inference, feature pipelines, notebooks, dataframes | **Python** (polars, numpy) | `py-code` (its `ml` and `data` references) |
| a hot path: tight loops, numeric kernels, parsers, anything Python or Go is too slow for; Rust cores for Python packages | **Rust** | `rust-code` |
| a web app with server rendering, SEO, or server-side data fetching | **Next.js** (App Router, TypeScript) | `ts-code` (its `nextjs` reference) |
| a dashboard or internal tool as a single-page app | **Vite + React + TypeScript** | `ts-code` (its `vite-react` reference) |
| a phone or tablet app (Expo or React Native; Android and iOS) | **Expo (React Native) + TypeScript** | `mobile-code`, with `mobile-build` and `mobile-testing` |
| a design: screens, a flow or a design system to settle before the real UI is built | **React + TypeScript + CSS (Vite) on mock data** | `ui-design`, with `mock-data` and `design-handoff` |

Serve a Python model behind a Go API, or from a small Litestar service when the model must run in
process. Move a measured hot path to Rust, called from Python through PyO3 or run as its own service.
Never start a new HTTP API in Python or Rust without a reason written in the PR.

## Non-negotiables

1. **Before any edit**, state the goal and the **done-predicate**: a command and its expected output. Don't wait for
   confirmation. If the evidence rules out the requested change, show it and stop.
2. **Pick one pipeline** from the table below: the one the request names, else `build`.
3. **Load the domain skill** before you write code. It carries the code standard and tested templates.
4. **Principles.** Read the `principles` page and the house rule its table names for this task; name in
   your reply each one that changed a decision. `money-path` always applies to orders, fills,
   executions, positions, balances, margin, risk limits, fees and P&L, and to the messages and tables that carry them.
   Beside it, `logic-proof` always applies to risky logic: amounts, limits, rounding, state changes, retries, duplicates,
   permissions. Its rules come before the code, in every pipeline that builds.
5. **Done** only when `make verify` exits 0 on the committed head: [once, in CI](../build-slot/SKILL.md#steps), or here when
   there is no CI. The link of that run or its tail is in your reply. Run every heavy build and
   test run of any language, also one that `make` or a script starts, as the **build-slot** skill says: for more than a minute
   `@PLUGIN@-build-slot --there <command>`, which takes another computer when one has a place; else a build as
   `@PLUGIN@-build-slot <command>`, and tests with `--no-slot`.
6. **Before review**, run the `deslop` skill over the diff.
7. **Respect the architecture.** Read the project's `ARCHITECTURE.md` before a structural change; never breach it
   (`make verify` runs the layering checks). A needed breach is a design change: the `architect` skill plus an ADR, in the
   same PR.
8. **Git and GitHub the one way** (the `github` skill): your agent name on every commit, `Created: <agent name>` on every
   issue, comment and PR body, a PR linked to its issue, and a merge only through the gate.

## Pipelines: exactly ten

Every request that plans, designs, builds, judges, tests or audits is one of these; there is no eleventh. Every one that
builds ends with the merge.

| Pipeline | Use it for | Flow |
|---|---|---|
| `playbook-build` | **the default**: any request to build that names no playbook | issue → architect plan → CTO/CEO checks it against the card and accepts → code → a PR each → the reviewer checks it against the plan and fixes, ≤3 rounds → CTO/CEO trusts the PASS and merges |
| `playbook-quick` | **only when the request names it**; no plan, **no check** | CTO/CEO issues → code → a PR each → CTO/CEO merges on mechanical conditions only (merge rules, required checks, the reported head, not behind, not a money path) |
| `playbook-solo` | **only when the request names it**; one agent asked directly, **no independent review** | that agent writes the issues → each in dependency order: own worktree, code with its tests, one PR, self-check, merge, confirm, close, remove the worktree → one report; it starts no other agent or bot |
| `playbook-plan` | only a plan is wanted | issue → architect plan comment → back to the CTO/CEO → accepts → stop, nothing built |
| `playbook-refactor-plan` | a refactoring plan is asked for | request → planner/architect reads every repository and issue and writes the new issues and what happens to each open one → CTO/CEO posts them unchanged: new first, then the replaced ones closed as not planned → stop, nothing built |
| `playbook-review` | comment on one existing PR | read → one PASS or FAIL comment → stop, nothing changed or merged |
| `playbook-ship` | take one existing PR to `main` | reviewer reviews and fixes, ≤3 rounds → merges and closes the issue, or stops |
| `playbook-test` | test software as its user does | request → tester writes the expected results, uses the app, API or CLI, confirms each failure → short report: pass or fail per function, evidence, bugs ready to file → stop, no code fixed, nothing merged |
| `playbook-security` | a security audit of a PR or a repository is asked for | request → the reviewer's agent scans, lists every outbound path, proves each finding locally → report: proven findings, issues ready to file → stop, no code changed, no verdict, nothing merged |
| `playbook-design` | a design is asked for, or screens whose look is not settled | issue → designer: a design PR on mock data, every state at desktop, tablet and mobile → the owner iterates with the designer and accepts one version → the reviewer judges that head → CTO/CEO merges → `playbook-build` builds the real UI from it |

**Choosing.** Decide for each message, before anything else:

- **A question** (how something works, why it is so, what changed, what is running) is answered read-only, with no
  pipeline, no edit and no delegation: `how`, `ketchup`, `interrogate`.
- **A request that names a playbook follows it.** Work that names none uses `playbook-build`; `ship` or `review` for an
  existing PR; `plan` when only a plan is wanted; `refactor-plan` when a refactoring plan is asked for; `test` when the
  request is to test or find bugs, not to change anything; `security` when an audit for leaks or vulnerabilities is asked
  for; `design` when a design is asked for, or the look of new screens is not settled.
- **Nobody picks `playbook-quick` by itself, nor `playbook-solo`.** Quick named for work with an open design question, or
  not safe for it (hard, security, a money path): say so and ask; do not switch silently. The same when a CTO/CEO bot is
  asked for `playbook-solo`, which it neither runs nor delegates.
- **A change of harness, model or effort:** the owner edits the team's agent table; nothing else sets them.
- **No done-predicate, no run.** Take it from the issue, the docs, past decisions or the project's verify command and
  record it; only when these give none, ask.

**Every pull request that is reviewed gets a security check too** (the `security-review` skill), besides the check that
it is correct: data going out that its accepted issue does not ask for is a FAIL, a proven finding blocks the merge, and
a PASS without the verdict's security section is refused. `playbook-quick` has no check at all, this one included.
In `playbook-solo` the author runs it on its own diff: a self-check, not an independent review.

**A developer delivers the complete issue in one PR:** the feature, unit tests and functional tests
([the rule](../developer/SKILL.md#what-you-deliver)). **The tester gets work only when a request asks for testing by
name** ([the rule](../bot-orchestration/SKILL.md#the-tester-only-on-request)).

**The weight is on the plan.** By default the owner approves and reviews no code: the architect plans carefully, the
CTO/CEO checks the plan against the card before accepting it, and in `build` and `ship` the reviewer checks the code
against the accepted plan; a departure from it is a finding. A `risk:money-path` change is never merged automatically,
and a project's own approval rules still apply. A project's [business rules](../principles/references/business-rules.md),
such as blocked windows and extra high-risk paths, are read before a merge or a deploy.

**The CTO/CEO only orchestrates:** it never plans, designs, codes, tests, deploys or reviews code, in any pipeline; each
of those jobs goes to the bot that holds the role, and only when no bot has it to an agent the CTO/CEO starts itself
([bot-orchestration](../bot-orchestration/SKILL.md)). So no bot runs `playbook-solo`: one agent a person asked directly
does. Before a run it reads the project's `README.md`, `ARCHITECTURE.md` and open issues, and checks the tools:

```bash
@PLUGIN@-cli doctor
@PLUGIN@-cli agents check          # the agent table is filled; names the team's own rows
```

Issues are written with `write-issue`, comments with `write-comment`, PRs with `work-package`. Anything built or merged
passes the [merge rules](../github/references/pull-requests.md#merge-rules): as shipped, an issue opened by an account
with write access (role admin, maintain or write) or the owner's comment approves it. Only the role the playbook names
merges, at the SHA it checked. A request to plan stops at the accepted plan; a request to review changes nothing.

## Methods

The [table of skills](#skills-in-this-plugin) names one for most tasks: `how` answers a question, `tdd` fixes a bug,
`db-migrations` changes a schema, `architect` designs across a function boundary, `docs-sync` brings docs back to the
code, `interrogate` and `blast-radius` try a risky diff, `logic-proof` and `replay-test` check risky logic, `verify-create`
gives a project its proof, `correct` turns a repeated mistake into a check. For a symptom in production, see
[where its logs, traces and errors are](references/incident.md). What these leave open:

- **Slow code:** a measured baseline first, then a profile of the real workload, and the same measurement after. A number
  goes through the **explain-the-number** principle before you report it.
- **A refactor that meets a bug** stops: the bug gets its own PR first. A change too big for one PR becomes a list of PRs,
  each green on its own and none depending on a later one.
- **A changed skill, prompt or model** is kept only after a blind comparison on real past tasks: not worse on any that
  matters, better on some.
- **Taking over work:** rebuild the goal from the original request, not from the last summary, and prove each "done" again.
- **Stopping before the end:** push the branch (a `wip:` commit is fine, never on `main`), stop the processes you started,
  and write on the PR or the issue what is proven, what is not and the next step.

## Subagents

- **Pick a row of the team's agent table, never a model:** `coding` for an agent that changes files when the table has
  that row, else the issue's difficulty (`simple`, `medium`, `hard`); `planner/architect` only for planning; a row of the
  team's own for the agents it is made for. [Which row](../bot-orchestration/references/routing.md) also says what is
  always rated `hard`; [harness](references/harness.md) says how in this harness. A missing row means stop and ask.
- **You own every subagent's work.** Read its diff before you report it.

## Asking and reporting

[One asking rule for every role and playbook](../principles/references/never-block-on-the-human.md): decide and record what
is reversible, and pause for what it lists under *Still ask*. "Don't stop" means keep going until the predicate is met.

The reply says what landed against the goal, each PR or commit link, the checks and their results, what you decided and
why, and what waits on the human. Every claim carries its evidence, or its label: measured, inferred or guess.

## Skills in this plugin

@SKILL_INDEX@
