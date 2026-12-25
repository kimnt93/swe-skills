---
name: bot-orchestration
description: "Before a bot delegates a job to another bot, on this or another computer, starts an agent or reports back: who holds which role, who may message whom, which row of the agent table an agent runs on, the commands."
metadata:
  group: process
  summary: "Bots delegate to bots and run their own agents; agents report only to their bot"
---

# Bot orchestration

| | **Bot** | **Agent** |
|---|---|---|
| What it is | a standing member with a name, a role, memory and chats | a sub-process of any coding CLI that a bot starts for one job |
| Lives | across jobs | until its job is done |
| Orchestrates | yes: its own agents, and delegates to other bots | **no** |
| Talks to | other bots, and the agents it started | **only the bot that started it** |

**The bot is the orchestrator. Agents do separate work and never talk to each other.**

**A bot never does the task itself.** Code, tests, deployment work, a review and its fixes, a plan's analysis: each goes
to the bot that holds the role, or to the bot's own agent on the right [row](references/routing.md). The bot's own work is
to decide, delegate, **verify** (run the evidence command, read the result) and report; where its playbook gives it the
issue, the decision comment or the merge, it does those itself.

`<this skill>` is the folder of this `SKILL.md`; `<github skill>` (any `<name skill>`) is the folder `github` beside it,
or `<prefix>-github` in an install whose folders carry a prefix. `@PLUGIN@-work` not found? Run
`python3 <github skill>/scripts/work.py` with the same words.

## The messages

| From → to | Use it to | Orca | Template |
|---|---|---|---|
| bot → bot | **delegate** a job | `send --to "bot:<name>" --chat new --type handoff` the first time, then `send --to "bot:<name>" --chat <child chat id> --type handoff` | [delegate](assets/delegate.template.md) |
| bot → its agent | **brief** it, then steer it | `@PLUGIN@-work delegate`, then `send --to dispatch:<id>` | [agent brief](assets/agent-brief.template.md) |
| agent → its bot | **report** the result, or ask | `worker_done`, `ask`, `escalation` | [agent report](assets/agent-report.template.md) |
| bot → bot | **status** when done or blocked | `send --to "bot:<name>" --chat <return chat id> --type status` | [bot report](assets/bot-report.template.md) |
| bot → bot | **follow up** on a delegated job: changes, merged, stopped | `send --to "bot:<name>" --chat <child chat id> --type handoff` | [follow-up](assets/follow-up.template.md) |

**A bot on another computer:** the same messages and the same child chat, sent with `--on <computer>`
([how](references/commands.md#a-bot-on-another-computer)).

A message to **your own** agent after its brief (`send --to dispatch:<id>`) is free text: it comes from its bot.
An agent is never given a bot's handoff: it gets an agent brief.

A short question between bots, with no job handed over, uses `--type question`, in the child chat. Every other route is **forbidden**:
agent → agent, agent → another bot, agent → a bot that did not start it, and a bot steering another bot's agent.

Check each message before you send it; the linter reads the template, so editing a template changes the rule:

```bash
python3 <this skill>/scripts/message_lint.py <delegate|agent-brief|agent-report|bot-report|follow-up> --body-file msg.md
```

Commands: [commands](references/commands.md). A full run: [example](references/example.md).

## One child chat per parent chat and bot

The **parent chat** is the chat you delegate from. Each bot you delegate to from it has **one child chat** for it.

- **First message** from a parent chat to a bot, also a question: `--chat new`, with **the job as the subject**, in two or
  three words. Orca titles the new chat `<sender bot name>: <subject>`.
- **Record the child chat's id**, by parent chat and receiving bot, where a resumed run can read it
  ([how](references/commands.md#the-child-chat)).
- **Rename the chat right away** to `<job> · <sender>`, such as `Staging disk space · CEO`: the job first, your short name
  last, **at most 25 letters**. The owner finds a chat by its name, and a phone shows no more of it. Rename it again when
  you send a job about something else. A name that a person gave it stays. The id is the address; the name is only for
  people.
- **Every later message** from that parent chat to that bot (the next job, a follow-up, changes, merged, stopped, a
  question) uses `--chat` with that id. **Never send delegated work to a bot with no `--chat`:** it lands in the
  receiver's Home Chat, which knows nothing about the job.
- **A different parent chat gets its own child chat.** A bot that delegates further does the same from its own chat,
  with the name of the job **it** hands over.
- **The child chat is gone, unknown, or more than one matches:** open a new one with `--chat new`, record the new id and
  put the context the receiver needs in that message. **Never guess a chat.**
- A status still goes to the parent's return address.

## One agent table

The CTO/CEO holds the team's [agent table](assets/agent-table.template.md): the rows `simple`, `medium`, `hard` and
`planner/architect`, each with a harness, a model and a reasoning effort, and where the team wants them `coding` and
rows of its own. It is the only place that sets them; a missing row means **stop and ask**. Every handoff tells the
receiving bot to start its agents from the table.
[Which row](references/routing.md).

## Start an agent

Write the [agent brief](assets/agent-brief.template.md) so that it stands alone: the agent has none of your chat. Then:

```bash
@PLUGIN@-work delegate --brief agent-brief.md --repo-selector <Orca repo> --worktree-name <id-lowercase> --dry-run
@PLUGIN@-work delegate --brief agent-brief.md --repo-selector <Orca repo> --worktree-name <id-lowercase>
```

It checks the brief, reads the row the brief names from the agent table and starts the agent on exactly that harness,
model and effort. It has no option to choose anything else, and a missing table or row stops it: ask the owner. A brief
that is at fault is refused with what to write instead. By default the agent gets a new worktree; `--worktree current`
is only for one that edits no tracked file, or when your own workspace is the task's.

**On another computer** when the job, the project or the team names one, else here: the same command with
`--on <computer>`. **Run its evidence command on that computer, in its worktree**, not in a copy here
([how](references/commands.md#an-agent-on-another-computer)).

A **one-off task** whose change you land yourself uses the same brief with `Deliver: commit only`, for a person or a bot.
Nothing lands because the agent said so: read its diff (`git diff origin/main...HEAD`) and run its evidence command in
its worktree first.

## Short replies

A reply or a status report is short: the result, the evidence, the head and what is left, and nothing the reader does
not need to act. Long explanation belongs only in the planner/architect's plans and issues, or where somebody asked for
it.

## Questions

Every role follows [the asking rule](../principles/references/never-block-on-the-human.md). A question takes the routes
above, up to the CTO/CEO: an agent asks only its bot (`ask`); a bot answers what the rule lets it and sends the rest to
the bot that delegated the job (`question`, or `Needs` in its status), never around it to the owner.

## Delegate a bot's job to that bot

**Roles, not names.** The skills of this plugin name roles only, never a bot. Which bot holds which role is each team's
own mapping skill, kept outside this repository: the orchestrating bot reads it first, and only without one reads the
bot list.

**Look first** (the team's mapping skill, else `ORCA bot list`). The bots of paired computers count too: the list shows them
with an `On:` line. When a bot has the role, hand it the job. **Do not start that role's agents yourself.**
A bot starts agents for **its own** job only. Only when no bot has the role may the delegating bot start the agent.

| Role bot | Owns | Does not |
|---|---|---|
| **CEO / CTO** | **only orchestrates**: writes the issues, runs the playbook (delegating, the plan decision, the merge its playbook gives it), reports to the owner | plan, code, test, deploy or review code itself, in any playbook; start an agent for a role another bot holds |
| **Architect** | the plan: analysis, the plan comment, sending it back | accept its own plan, build |
| **Developer** | the code job: difficulty, agents, worktrees, verification, the PR, the report | write the code itself, design or priority calls, review of its own PR, the merge |
| **Designer** | a `design` lane issue in [playbook-design](../playbook-design/SKILL.md): the design PR on mock data in the design repository, each version the owner asks for, the report | call a real API or use real data, make variants, build the product's UI, touch a product repository, the merge |
| **Tester** | [only when a request asks for testing](#the-tester-only-on-request): a [playbook-test](../playbook-test/SKILL.md) run (test as a user, report, fix nothing), or a `test` lane issue the request wants the tester to build, built and reported like the developer's | take over a developer's unit or functional tests, judge a PR as its reviewer, the merge |
| **Devops** | an `ops` lane issue: deployment, CI and infrastructure work, built and reported like the developer's | deploy, write on a server or touch production without the owner's go (a staging deploy through the project's normal pipeline, within its deploy rules, needs none), the merge |
| **Reviewer** | the verdict on a PR it did not write, drafted by its own agents, with its [security and outbound-data check](../reviewer/SKILL.md#security-and-outbound-data); in `build` and `ship` also the fixes and the check against the accepted plan, and in `ship` the merge; a [playbook-security](../playbook-security/SKILL.md) audit: proven findings, change nothing | build the PR it judges; take part in `quick`, which has no check |

Each role is the same rule: the bot that holds it does the job through its own agents. With no tester or devops bot, the
developer bot builds that issue; with no bot for a role at all, the CEO/CTO starts its own agent for it, named
`<bot name> / <role>`.

**"Ended its turn without a reply"** is not proof that a bot did nothing: Orca can say it right after the bot reported,
because a `status` is not a reply to the handoff. **Look for its status first** (your chat,
`ORCA orchestration inbox`). It arrived: that is the report, so verify it and continue. None arrived (for example the
bot is out of quota): the job is still **that bot's**. Do not redo it, call it dropped, or start its role's agents. Tell
the owner which bot, which job and why, and let them decide.

An analysis, a check or a search that is part of a bot's own job may use its own agent: a CEO may start one to read the
state of its issues, not to build them.

### The tester only on request

**The tester gets work only when a request asks for testing by name** ("test it", "have the tester ...",
`playbook-test`). No pipeline creates a test package or sends one to the tester by default. A developer's unit and
functional tests are never moved to the tester, a later package or a `test` lane issue: they are part of
[what the developer delivers](../developer/SKILL.md#what-you-deliver). A `test` lane issue nobody asked the tester for
is the developer's. A requested test run is [playbook-test](../playbook-test/SKILL.md).

## What a role bot does with a handoff

1. Runs the gate (`python3 <github skill>/scripts/issue_gate.py issue <n> --repo <owner>/<repo>`),
   [rates the issue and reads that row of the agent table](references/routing.md), and **briefs one agent** in the
   issue's worktree. Independent issues run in parallel, each with its own agent. Then it **ends its turn**.
2. When the agent reports, **verifies**: sees the PR open and its checks green on the reported head, runs the evidence
   command itself unless [CI ran it there](../build-slot/SKILL.md#steps), and reads the diff against the owned files. A claim
   is not proof.
3. Sends the bot that delegated the job one **status** with the result and its evidence, and ends its turn. Feedback comes
   back the same way, and goes to the same agent or a new one.
4. Releases every agent that has settled ([how](references/commands.md#after-the-job)); its worktree goes when the
   playbook says so.

## Agents separate their work

- **One agent, one slice, one worktree at a time.** Two agents never write in the same worktree or own the same file.
- One issue normally takes one agent. Split it only into slices that run **one after another** in that worktree, or that
  are really separate issues.
- An agent starts **no helpers**, even where its launch text offers it: say so in the brief.
- What one agent needs from another goes **through the bot**: the bot reads the first report and writes it into the
  second brief.

## Names

The brief gives the agent its name; commits are authored by it and texts end `Created: <name>`. The PR says which row of the agent
table did the work.

| The bot that starts the agent | The agent's name |
|---|---|
| holds the role (the developer bot starts a developer agent) | **the bot's name** |
| does not, because no bot has the role (a CTO starts a developer or reviewer agent) | `<bot name> / <role>`, such as `CTO (example) / developer` |

So whoever judges a PR never has the writer's name: a CTO can accept its own developer agent's PR, and its reviewer agent
is a different writer from its developer agent.

## Never

- Start another role bot's agents, or take over its job, while that bot exists.
- Do a task yourself: plan, write the code or tests, deploy, fix a finding or do the review reading in the bot's own chat.
- Let an agent message another agent or another bot, or start its own helpers.
- Report an agent's claim you did not verify, or let an agent a bot started decide, accept or merge.
- Poll a healthy agent or bot: end your turn; Orca wakes you.
