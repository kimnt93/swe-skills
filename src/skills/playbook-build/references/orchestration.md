# Who gets what

The commands are in [bot-orchestration](../../bot-orchestration/references/commands.md): your return address, the first
message to a bot, every later one, your own agent, the status back. This page says which message goes when.

**Before you send:** which bot holds the role (your team's mapping skill, else `ORCA bot list`), and is somebody on these
files already (`ORCA worktree ps --since 2h`)? One job has one bot: if somebody has it, write to that chat.

| When | From → to | Subject | Example |
|---|---|---|---|
| stage 2 | CTO/CEO → architect | `PLAN <ID>: <outcome>` | [brief](../assets/example/architect-brief.md) |
| | architect → CTO/CEO | `PLAN READY <ID>` or `PLAN BLOCKED <ID>` | [report](../assets/example/plan-report.md) |
| stage 3, once per issue | CTO/CEO → builder | `BUILD <ID>: <outcome>` | [developer](../assets/example/developer-brief.md), [devops](../assets/example/devops-brief.md), [docs](../assets/example/docs-brief.md) |
| | builder → CTO/CEO | `PR READY <ID>` or `PR BLOCKED <ID>` | [handover](../assets/example/return-report.md), [blocked](../assets/example/report-b.md) |
| stage 4, once per PR | CTO/CEO → reviewer | `REVIEW <ID>: PR #<n>`, with the plan's link | [brief](../assets/example/reviewer-brief.md) |
| | reviewer → CTO/CEO | `REVIEW PASSED <ID>` or `REVIEW STOPPED <ID>`, with the rounds and the commits it pushed | [report](../assets/example/review-report.md) |
| a red check, or behind `main` | CTO/CEO → reviewer | `<ID>: behind main, rebase and judge the new head` | |
| after the merge | CTO/CEO → reviewer | `MERGED <ID>: remove your worktree` | |

The first message from your chat to a bot goes to `--chat new`, with the job as its subject; record the new chat's id,
rename the chat, and use the id for every later one
([the child chat](../../bot-orchestration/references/commands.md#the-child-chat)):

```bash
ORCA orchestration send --to "bot:<developer>" --chat new --type handoff --subject "<job>" --body-file developer-brief.md
ORCA chat rename --session <child chat id> --name "<job> · <your short name>"    # the id without 'chat:'
ORCA orchestration send --to "bot:<developer>" --chat <child chat id> --type handoff --subject "BUILD <ID>: <outcome>" --body-file developer-brief.md
```

**No bot holds the role:** start your own agent, named `<your name> / <role>`, with an agent brief
([builder](../assets/example/agent-brief-developer.md), [reviewer](../assets/example/agent-brief-reviewer.md)) on the
issue's [row](../../bot-orchestration/references/routing.md). It reports to you with `worker_done`.

```bash
@PLUGIN@-work delegate --brief agent-brief.md --repo-selector <Orca repo> --worktree-name <id-lowercase>   # a reviewer: review-pr-<n>
```

A reviewer's agent never judges what it built. It runs on the issue's row like any other: never go around the table to get
another model. Started this way it brings the PR's branch into its new worktree itself:
`git fetch origin <branch> && git switch -c review/pr-<n> origin/<branch>`.

At the end nothing is left over: `ORCA worktree ps` shows no worktree of this run, and `ORCA orchestration worker-list` no
running worker (`worker-release` closes a terminal, it removes no worktree).
