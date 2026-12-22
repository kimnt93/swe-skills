# The router and its playbooks

`/swe` (the skill `router` in the source) is the one entry point. It does not write code: it decides
how the work will be done, then makes sure it is proven.

### router

**What it is.** The front door of the plugin. It restates the goal, picks the language, picks a playbook,
loads the skills and principles that apply, delegates to agents on a row of the team's agent table, and refuses to finish until
`make verify` passes on the committed head.

**Use it when.** At the start of any non-trivial task: a feature, a bug, a performance problem, a
migration, an incident, a refactor, a question about the code. With no request it prints every skill.

**Say.**
- `/swe` (print the plugin)
- `/swe the orders consumer double-counts events when Kafka redelivers. repro first, then fix and verify.`
- `/swe add a Cancel button to the orders dashboard`

**What happens.**
1. **In your own words:** it states the goal, the smallest change that meets it, and the *done-predicate* (a command and its expected output). It does not wait for confirmation, but if the evidence rules the request out it shows that and stops.
2. **Language:** the choice follows the job (below). An existing repo's language wins.
3. **Playbook:** it picks one from the table in this page and opens a todo list with that playbook's steps.
4. **Skills and principles:** it loads the domain skill (for example `go-code`) and each principle whose "applies" line matches; `money-path` always applies to orders, fills, executions, positions, balances, margin, risk limits, fees and P&L, and to the messages and tables that carry them.
5. **Delegation:** every subagent runs on a row of the team's agent table, which alone sets harness, model and reasoning effort; the router reads their diffs itself.
6. **Proof:** `make verify` on the committed head; its tail goes in the reply.

**Which language.**

| The job | Language |
|---|---|
| HTTP APIs, services, Kafka consumers, workers | Go with Fiber v3 (default) |
| ML: training, evaluation, inference, data pipelines | Python (polars, numpy) |
| hot paths, Rust cores for Python, low-latency services | Rust |
| server-rendered web apps | Next.js (App Router) |
| dashboards and internal tools | Vite + React + TypeScript |

**You get.** A reply with the goal, what changed, the principles that shaped decisions, the `make verify`
output, and what could not be checked. **Files.** `references/` holds the 18 playbooks below plus
`harness.md` (how to start a subagent, ask the human, keep a todo list in each harness).

---

## Engineering methods

These are methods used inside a CTO pipeline, not separate pipelines.

Each playbook is a short procedure with a proof and a reply shape. The router picks one; you can also
say its name ("use the hillclimb playbook").

### investigation

**What it is.** Read-only answers. **Use it when** you ask how something works or why it is that way.
**Steps.** Restate the question; map the subsystem (`how`) or read its history (`why`); cite every claim
with `file:line`, a commit, a PR or a log line; stop and re-route if the answer shows a bug.
**You get** the answer first, then the evidence, then what is still unknown. No PR.

### bug-fix

**What it is.** Reproduce first, fix at the root, prove it on the real surface. **Use it when** something
behaves wrongly. **Steps.** (1) write the failing test at the cheapest real level (Go table case or
`-tags integration`; pytest; Rust `#[test]` or `proptest`; Vitest or Playwright) and watch it fail for the
reported reason; (2) find the root cause by bisecting hypotheses against git history, Loki logs, Tempo
traces and Sentry; (3) plan the fix (the `architect` skill if it crosses a function boundary) and delegate
it with the test as the target; (4) prove: the test passes, `make verify` passes, the symptom is gone on the
real surface; (5) add a guard only if the bad state is legitimate input. **You get** the root cause in one
sentence and the failing-then-passing test.

### feature

**What it is.** New behaviour, built inside out and proven live. **Use it when** you want something added.
**Steps.** Pick the language; map the affected code (`how`); run `architect`; build in order (Go: domain,
port, adapter, handler, wiring; Python ML: load, features, model, evaluate, artefact, serve; Rust: types,
pure core, I/O at the edge; frontend: API client, data hook, component, route); one commit per verifiable
unit, with independent slices (backend endpoint, frontend page) on parallel subagents once the contract is
settled; prove on the real surface; `interrogate` if the design is contested. **You get** what was built,
the decisions and why, the proof, and what waits on the owner, if anything.

### refactoring

**What it is.** Change structure, keep behaviour identical. **Use it when** code is hard to follow or to
extend. **Steps.** Pin behaviour with characterization tests through the public surface; delete dead code
first; name the target shape; move in small green steps (migrate every caller and delete the old API in the
same wave; use a codemod for many call sites); keep the change only if it lowers reader load; stop and fix a
bug in its own PR if you find one. **You get** the pin, the steps, and what got simpler.

### migration

**What it is.** Schema and data changes that stay reversible until the last step. **Use it when** a table,
column, index or constraint changes. **Steps.** Name the end state and every reader and writer of the touched
tables; split into expand, migrate (dual-write, batched backfill, switch reads), contract (drop, marked
destructive); lint with `check_migrations.py`; try up, down, up on a real PostgreSQL; measure a backfill's
rows per second before it runs anywhere shared; money-path tables are row `hard` of the agent table and the contract
phase needs your go. One PR per phase. **You get** the phases, the proof per phase, the backfill numbers.

### multi-phase

**What it is.** A change too big for one PR becomes an ordered list of PRs, each landable and green.
**Use it when** the work spans services or releases. **Steps.** Skip it if one or two PRs suffice; settle
open questions with prototypes; write the phase list with the goal, files, evidence and "must not break" per
phase (deletions, then types/ports/migrations, then behaviour, then callers, then removal of the old path);
each phase is one PR and never depends on a later one. In a `swe-cli` run each phase is a card.

### perf-issue

**What it is.** Measure, then fix from the profile. **Use it when** something is slow or heavy.
**Steps.** Reproduce with a number (`hey`, `k6`, `go test -bench`, `pytest-benchmark`, criterion, Lighthouse);
profile (see `profiling`); fix in order: do less work, batch, cache (with a stated invalidation rule), better
algorithm, then a faster language for the hot path (Rust, measured); re-measure with the same harness and
vet it with the explain-the-number principle. **You get** baseline to after, the limiter, the fix, and proof the number
is real.

### profiling

**What it is.** Reading a profile or trace. **Use it when** you have a capture to interpret.
**Tools.** Go `pprof` and `go tool trace`; Python `py-spy` and `memray`; Rust `cargo flamegraph`, `perf`,
`heaptrack`, `tokio-console`; frontend DevTools and the React Profiler. **Steps.** Open it with the right tool
(large ones in a subagent), find the heaviest frames or retainers, map the hot frame to `file:line`, diff a
before and an after, and label a single profile's reading a hypothesis. **You get** a cited diagnosis.

### hillclimb

**What it is.** Sustained improvement of one metric, one change at a time. **Use it when** you want, for
example, p95 under 20 ms or a model score above a floor. **Steps.** Fix the metric, its direction and a stop
predicate with a floor on attempts; build and freeze a measurement harness (median of N, prints its error
count and the work done); keep a decision log outside the tree; each iteration names a mechanism, a subagent
makes the change in its own worktree, you measure, and keep it only if the metric moves past noise with the
tests green; one commit per kept win; on a plateau change category. **You get** baseline to final, attempts
kept and reverted, and the next idea.

### incident

**What it is.** Diagnose a live symptom from what production already records. **Use it when** errors,
latency or data look wrong right now. **Steps.** Define the symptom precisely; read Sentry/GlitchTip, Loki,
Tempo and Grafana newest first; correlate the first bad timestamp with deploys, config and dependency health;
reduce to a repro (or add missing instrumentation in its own PR); mitigate only reversibly (rollback, flag;
a deploy needs your go); then run `bug-fix` with the repro as the failing test.

### prototype

**What it is.** Throwaway code that settles a question by running it. **Use it when** the open question has a
measurable answer ("is a Redis stream fast enough at 5k msg/s?"). **Steps.** Write the question as a choice;
build the smallest sketch per alternative (2 to 3) in a scratch branch; run each on the same input; present
each option's result and your pick; delete the sketches and carry the decision, not the code.

### babysit

**What it is.** Get a PR to merge-ready; never merge. **Use it when** CI is red, there are review threads or
conflicts. **Steps.** Declare a mode (`drive`, `check`, `threads`); work the lowest unmerged PR of a stack
only; in order: conflicts (report which branch needs a rebase), review threads (verify each claim, fix real ones
with a failing test first), CI (read the failing job's log; a failure outside the diff is a stale base; one
re-run for a flake, a second identical failure is real); batch fixes into one push. **You get** the PR's state
and what waits on a human.

### opening-a-pr

**What it is.** The way every change is submitted. **Steps.** Branch `<type>/<issue>-<slug>`; small
Conventional Commits, each green; formatters, linters and `deslop` before commit; `make verify` on the
committed head; a body with Why, What changed, Scope, Blast radius, Verification and `Closes #N`;
`pr_lint.py` clean; open ready (not draft). Details: the `github` skill.

### autonomous-run

**What it is.** Drive a long task to a checkable predicate without stopping. **Use it when** you say "going
to bed" or "run until done". **Steps.** Write the exit predicate first; pick a wake mechanism for the harness
(`/loop`, `--max-time`, a scheduled run); each iteration makes the smallest justified change, checks it,
commits or reverts; fix blockers yourself in their own PR; log each iteration; stop at the predicate, never
earlier, never by relaxing it. Follow with `ketchup`.

### session-pickup

**What it is.** Take over earlier work without trusting its claims. **Steps.** Find the trail (branch, PR,
card comments, the last transcript of this workspace); rebuild the goal and predicate from the original
request; check real state (`git status`, `gh pr checks`, `make verify`); re-verify every "done"; continue
from the first unproven unit.

### pause-safely

**What it is.** Stop so someone else can resume. **Steps.** Finish or revert the unit in progress; commit a
`wip:` commit and push it (never to `main`); write the handoff (goal, predicate, proven, unproven, next step,
any process to stop) in the PR body or card comment; stop the processes you started.

### figure-it-out

**What it is.** No playbook fits, so design one. **Steps.** Frame (predicate, scope, rigour: more for
one-way doors and money-path); design the workflow (units, riskiest first, harness before work, what runs in
parallel); run the loop with a VERIFIED, NOT VERIFIED or INCONCLUSIVE verdict per unit; keep a decision
trail; hand back after checking the whole against the predicate. If the playbook will recur, propose it as a
new one.

### eval

**What it is.** Change a skill, prompt or model choice only after a blind comparison. **Use it when** you
edit a skill substantially or consider another model for a row of the agent table. **Steps.** Fix 5 to 10 real cases
and what good looks like before running; prepare each candidate in a clean directory; run every case on every
candidate; judge blind with a model from another family; check the transcripts, not the self-reports; keep the
change only if it is not worse on any case that matters.

### harness (a reference, not a playbook)

`harness.md` maps each abstract action (start a subagent, ask the human, todo list, wake later, project-local
skill path) to Claude Code, oh-my-pi and Codex. Which harness, model and effort an agent runs on is not here: only
the team's agent table says it.

## Playbooks: ten pipelines

They use the `write-issue`, `write-comment` and `work-package` formats; the role each playbook names merges, under the
merge rules. There is no eleventh playbook, and every one that builds ends with the merge. A request that names one follows
it; with none named, the CTO/CEO uses `playbook-build`. Nobody picks `playbook-quick` or `playbook-solo` by itself. The CTO/CEO only
orchestrates: it never plans, codes, tests, deploys or reviews code. By default the owner approves and reviews no code:
the weight is on the plan, and the reviewer checks the code against it. Every reviewed pull request also gets the
security and outbound-data check ([security-review](process.md#security-review)).

### playbook-build

**What it is.** The default, in four stages: issue → plan → code → ship. (1) The CTO/CEO's card; (2) the architect plans
it carefully, and the CTO/CEO checks the plan against the card before it accepts it; (3) one package issue per PR, which
the merge rules approve when an account with write access opened it, each built with its unit and functional tests by the developer (devops
for `ops`; the tester only when the request asks for testing) in its own worktree, which opens the PR, hands it over and removes the worktree; (4) a reviewer checks
the code against the issue and the accepted plan (a departure is a finding), fixes its findings, at most 3 rounds → the
CTO/CEO trusts the PASS, checks it mechanically (`can-merge`, the merge rules, the required checks) and merges, then
closes the card when every child is merged, or reports the stop. The reviewer's own fixes are checked by nobody else,
and the PASS names them; a money path is never auto-merged. **When.** Any request to build that names no playbook.
**Files.** The orchestration commands, an example with a plan departure, a blocked package and a second wave, and its
messages.

### playbook-plan

**What it is.** CTO/CEO planning card or epic → architect (bot or delegated worker, through orchestration) → one plan
comment (`write-comment`) → sent back to the CTO/CEO → decision → stop. No code, branch or PR. **When.** Only a plan
is wanted. Inside `build` the same steps are stage 2, and the run goes on.

### playbook-quick

**What it is.** Issue → code → PR → merge, with **no check**: no plan, no reviewer, no verdict, no rounds. CTO/CEO issues, each
marked `Pipeline: quick` (a parent when there is more than one) → each developer in its own worktree runs the issue's `Done when`, opens one PR,
keeps the required checks green and sends it back with its head SHA → the CTO/CEO, without reading the diff, merges only
when the merge rules allow it, the required checks passed, the branch is not behind, the head is the reported one and it
is no money path (`can-merge --unreviewed --head`), and confirms; otherwise it returns it to the same developer, at most 3 times (each return
a comment on the PR; a clean rebase after another quick PR merged is free), or stops it (PR and branch stay on GitHub) → the developer removes the worktree. **When.** Only when the request names it. **Files.** The
orchestration commands, an example and its messages.

### playbook-solo

**What it is.** One agent, from problems to merged pull requests. It writes the problems as issues, then for each, in
dependency order: its own worktree and branch, the complete issue with unit and functional tests, one PR, a self-check
on one head (merge rules, `Done when`, required checks, not behind, no conflict, `security-review` of the diff), a
rebase merge of that head, confirm, close, remove the worktree. One report at the end. It starts no other agent or bot
and hands nothing over. **The self-check is not an independent review** and posts no verdict. A money path stops with
the PR open; a blocked issue stays open with its PR and branch, and independent issues go on. The gate scripts are
unchanged: `can-merge` can allow no solo merge, so solo's own steps hold what it would refuse. **When.** Only when the
request names it, given by a person to one agent: no bot runs or delegates it. **Files.** An example PR body, merge
comment and report.

### playbook-refactor-plan

**What it is.** Planning only, for a refactoring: the CTO/CEO passes the request to the planner/architect, who reads every
repository in scope and its issues and writes a bundle: a parent card, every new issue complete (analysis, recommended
solution, owned files, waves, `Done when`) and a `remove` or `keep` for every open issue. The CTO/CEO does no work on it:
`refactor_bundle.py post` creates the new issues, fills in their numbers, then closes each removed one as not planned
with a short comment. Nothing is deleted, an issue with an open linked pull request stays open and is reported, and a
rerun creates no duplicate. No code, branch, PR or merge. **When.** A refactoring plan is asked for. **Files.** The
bundle format, an example run with its messages and an example bundle.

### playbook-review

**What it is.** Read one pull request, its issue and diff, run its checks when the code is safe to run, and post one
`PASS` or `FAIL` comment at the head SHA. Nothing is edited, pushed or merged. **When.** Someone asks for a review.

### playbook-ship

**What it is.** One existing PR: the reviewer reviews it, fixes its findings, reviews again for at most 3 rounds, then
merges it and confirms its issue closed, or stops it with the PR left open. It needs an issue the merge rules approve,
and a reviewer who did not write the PR; when the issue comes from an accepted plan, the review checks the code against
it. **When.** Ship, finish or land a PR. **Files.** An example.

### playbook-test

**What it is.** Testing only. The CTO/CEO sends the target, its environment, the functions, the names of the account
variables and what is allowed to the tester, who writes the expected result of every step before running, uses the
software as its user does (`web-testing`, `api-cli-testing`), runs each failure again and returns a short report: pass
or fail per function, evidence paths and bugs ready to file. No code is fixed, no branch, PR or merge; issues are filed
only when asked. The safety rules of a test run bind it: no production action that spends, trades, deletes or messages
real people without explicit approval. **When.** Test, QA or find bugs in a running app, API or tool. **Files.** An
example run with its messages.

### playbook-security

**What it is.** A security audit on request, auditing only. The CTO/CEO sends a pull request or a repository to the
reviewer, whose agent works from a clean checkout: it scans, lists every path data leaves by with the issue that asks
for it, works the security topics, proves each finding with a command on its own machine and returns a report with the
proven findings, what was not checked and issues ready to file. The CTO/CEO runs each proof again and reports. No code
is changed, no verdict posted, nothing merged; issues are filed only when asked. **When.** Audit, check for leaks or
vulnerabilities, or list what a project sends out. **Files.** An example run, its messages, an example report and a
ready-to-file issue.

### playbook-design

**What it is.** Design first. The CTO/CEO writes a design card on the design repository and sends it to the designer,
whose agent writes the design as a running React + TypeScript + CSS app on mock data (`ui-design`, `mock-data`) and opens
a design PR with every state of every screen screenshotted at desktop, tablet and mobile in CI (`design-handoff`). The
owner, or the CEO for them, answers on the card; the designer pushes each new version to the same PR until the owner
accepts one by its SHA. The design is frozen at that head: a reviewer judges it (the checks, the security and
outbound-data check, the head is the accepted one) without judging the look or fixing anything, and the CTO/CEO merges
it through the usual gate. Then `playbook-build` builds the real UI from the merged commit. One design per request, no
variants; the designer never calls a real API and never merges. **When.** A design is asked for, or the look of new
screens is not settled. **Files.** An example run with its commands, the card, the briefs, the report, the design PR,
the acceptance and the merge comment.
