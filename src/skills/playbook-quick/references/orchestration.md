# Who gets what

The commands are in [bot-orchestration](../../bot-orchestration/references/commands.md): your return address, the first
message to a bot, every later one, your own agent, the status back. This page says which message goes when.

**Before you send:** which bot holds the developer role (your team's mapping skill, else `ORCA bot list`), and is somebody
on these files already (`ORCA worktree ps --since 2h`)? One issue has one developer: if somebody has it, write to that
chat.

| When | From → to | Subject | Example |
|---|---|---|---|
| once per issue | CTO/CEO → developer | `BUILD <ID>: <outcome>` | [brief](../assets/example/developer-brief.md) |
| the PR is open, or blocked | developer → CTO/CEO | `PR READY <ID>` or `PR BLOCKED <ID>` | [report](../assets/example/return-report.md) |
| a return, posted on the PR first | CTO/CEO → the same developer | `<ID>: PR #<n> checks red, fix and report the new head`, or `behind main, rebase and report` | [rebase](../assets/example/rebase.md) |
| the merge is confirmed | CTO/CEO → developer | `MERGED <ID>: remove your worktree` | [message](../assets/example/cleanup-merged.md) |
| you stopped it | CTO/CEO → developer | `STOPPED <ID>: stop and remove your worktree` | [message](../assets/example/cleanup-stopped.md) |
| the worktree goes | developer → CTO/CEO | `DONE <ID>` | [report](../assets/example/cleanup-report.md) |

The first message from your chat to a bot goes to `--chat new`, with the job as its subject; record the new chat's id,
rename the chat, and use the id for every later one
([the child chat](../../bot-orchestration/references/commands.md#the-child-chat)):

```bash
ORCA orchestration send --to "bot:<developer>" --chat new --type handoff --subject "<job>" --body-file delegate-<id>.md
ORCA chat rename --session <child chat id> --name "<job> · <your short name>"    # the id without 'chat:'
ORCA orchestration send --to "bot:<developer>" --chat <child chat id> --type handoff --subject "BUILD <ID>: <outcome>" --body-file delegate-<id>.md
```

**No bot holds the role:** one agent of your own and one new worktree per issue, never `--worktree current`, on the
issue's [row](../../bot-orchestration/references/routing.md). Steer it with `--to dispatch:<dispatch_id>`; it reports with
`worker_done`.

```bash
@PLUGIN@-work delegate --brief agent-brief-<id>.md --repo-selector <Orca repo> --worktree-name <id-lowercase>
```

**Waves as tasks (optional):** `run-create`, then `task-create --deps '["<task_id>"]'` shows the waves of your own agents in
one Run. A ready task is not a merged PR: start a dependent one only after you have **merged** what it depends on.

At the end nothing is left over: `ORCA worktree ps` shows no worktree of this run, and `ORCA orchestration worker-list` no
running worker (`worker-release` closes a terminal, it removes no worktree).
