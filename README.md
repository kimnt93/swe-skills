# swe-skills

Software-engineering skills for coding agents. An agent that has them picks the language for the job, works from tested
templates and one set of house rules (issues, branches, commits, pull requests), and does not call a task done until the
project's own `make verify` passes. Ten **playbooks** let a team of bots in **Orca** take a problem to a merged pull
request.

## Who it is for

- **You use a coding agent** (Claude Code, Codex, omp or another harness that reads skills) and build on this stack: Go
  APIs, Python for ML and data, Rust for hot paths, Next.js or Vite + React, PostgreSQL, Redis, Kafka, Docker Swarm.
  The choices are in [STACK.md](STACK.md). The skills describe this one stack; with other choices you get less from them.
- **You run a team of bots in Orca** that plan, build, review and merge.

## Install

Paste this line into your agent:

```text
Run `curl -fsSL https://raw.githubusercontent.com/kimnt93/swe-skills/main/INSTALL.md`, read all of it, and follow it to install these skills into the harness you run in.
```

The agent shows what it will change, installs into that one harness, checks that the skills are there, and tells you how
to start. Your other plugins, skills and settings stay as they are. To update or remove the skills, paste the same line
and say so. The commands in [INSTALL.md](INSTALL.md) also work by hand.

## Use

Start with the entry command and say what you want:

```text
/swe fix: cancelled orders still show as open
/swe add a cancel-order endpoint and a Cancel button
/swe the order list endpoint is slow
/swe why do we retry three times in the order client?
```

It is `/swe` in Claude Code, `$swe:swe` in Codex and `/skill:swe` in omp; elsewhere name the skill `swe`. With no request
it lists every skill. A plain request works too: an agent opens the skill that fits. For "done" to mean something, a
project needs `make verify`: `/swe:verify-create` writes it.

### Playbooks

Name one as `/swe:playbook-<name>`. With none named, work to build uses `build`.

| Playbook | Use it for | It ends with |
|---|---|---|
| `build` | work to build: plan, code, review, merge | the pull requests merged |
| `design` | screens to settle before they are built | a merged design on mock data |
| `plan` | a plan and nothing more | an accepted plan on the issue |
| `refactor-plan` | a refactoring, planned as issues | the issues posted, no code |
| `review` | one pull request to judge | one PASS or FAIL comment |
| `ship` | one pull request to land | it is merged, or stopped with the reasons |
| `test` | running software to test as its user does | pass or fail per function, with evidence |
| `security` | a pull request or a repository to audit | proven findings, ready to file |
| `quick` | only by name: **no plan and no check** | the pull requests merged |
| `solo` | only by name: one agent, **no independent review** | the pull requests merged |

They work through GitHub, so `gh` must be logged in. Where a bot starts an agent they also need Orca and your team's
agent table, which says what harness, model and reasoning effort an agent runs on. There is no default:
[fill it once](docs/runbooks.md#1-fill-the-agent-table).

### What stays with you

- An issue from someone without write access is built only after you comment `Accepted by owner.` on it. An issue from an
  account with write access, your agents included, needs no approval.
- A pull request labelled `risk:money-path` is never merged without you.
- A pull request that is stopped stays open, and you decide.
- Agents ask you only about what cannot be undone, money, production, publishing and access. The rest they decide and
  write down.
- Your own rules, such as a blocked merge window or an extra high-risk path, hold when the project's `AGENTS.md` states
  them.
- One command per job, `swe-work start`, `submit`, `merge` or `delegate`, holds these rules and refuses when one is not met,
  also for a `quick` or `solo` merge. Agents run it themselves; GitHub does not enforce it.

## Where the rest is

| Read | For |
|---|---|
| [INSTALL.md](INSTALL.md) | install, update, uninstall, and what to do when something is different |
| [docs/skills.md](docs/skills.md) | every skill in a line, with a link to it |
| [STACK.md](STACK.md) | the stack that the skills assume |
| [docs/runbooks.md](docs/runbooks.md) | the steps only a person can do: the agent table, a Mac for iOS builds, publishing |
| [cli/README.md](cli/README.md) | the `swe-cli` command and `config.json` |
| [AGENTS.md](AGENTS.md), [docs/development.md](docs/development.md) | changing this repository |
