# Who gets what

The commands are in [bot-orchestration](../../bot-orchestration/references/commands.md): your return address, the first
message to a bot, every later one, your own agent, the status back. This page says which message goes when.

**Before you send:** which bot holds the architect role (your team's mapping skill, else `ORCA bot list`), and is somebody
planning this card already (`ORCA bot chats --bot "<name>"`, `ORCA worktree ps --since 2h`)? One card has one architect.

| When | From → to | Subject | Example |
|---|---|---|---|
| step 2 | CTO/CEO → architect | `PLAN <ID>: <outcome>` | [brief](../assets/example/architect-brief.md) |
| step 4 | architect → CTO/CEO | `PLAN READY <ID>` or `PLAN BLOCKED <ID>` | [report](../assets/example/return-report.md) |
| step 5, changes | CTO/CEO → architect | `PLAN <ID> v2: changes required`, with the decision comment's link | |

The first message from your chat to a bot goes to `--chat new`, with the job as its subject; record the new chat's id,
rename the chat, and use the id for every later one
([the child chat](../../bot-orchestration/references/commands.md#the-child-chat)):

```bash
ORCA orchestration send --to "bot:<architect>" --chat new --type handoff --subject "<job>" --body-file delegate.md
ORCA chat rename --session <child chat id> --name "<job> · <your short name>"    # the id without 'chat:'
ORCA orchestration send --to "bot:<architect>" --chat <child chat id> --type handoff --subject "PLAN <ID>: <outcome>" --body-file delegate.md
```

**No bot holds the role:** start your own agent on the row `planner/architect` with an
[agent brief](../assets/example/agent-brief.md). It edits no tracked file, so it may run in your own workspace when that
is a checkout of the repository; else leave `--worktree current` out and give it
`--repo-selector <Orca repo> --worktree-name <id-lowercase>-plan`.

```bash
@PLUGIN@-work delegate --brief agent-brief.md --worktree current
```
