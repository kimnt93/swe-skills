---
name: playbook-quick
description: "Only when the request says quick: problem to issues, one PR each, merged on mechanical checks alone, with no plan and no code review. When no playbook is named, use playbook-build."
metadata:
  group: start
  summary: "Quick, only when named: CTO issues, developer PRs, CTO merges on mechanical checks only; no review"
---

# Playbook: Quick

**Only when the request names `playbook-quick`.** A problem goes in; each issue ends **merged** or **stopped**. **No
architect** and **no check**: the CTO/CEO merges on the issue's own `Done when` and the required checks alone, and nobody
reads the code.

| Step | Who | Does |
|---|---|---|
| 1 | CTO/CEO | writes the issues and runs the gate |
| 2 | CTO/CEO | sends each to the developer's bot, ends its turn |
| 3 | developer | builds one issue in its own worktree, opens one PR, waits for green checks, reports the head |
| 4 | CTO/CEO | checks the mechanical conditions, merges and confirms; or returns it to the developer, at most 3 times |
| 5 | CTO/CEO | or stops it: the PR stays open |
| 6 | developer | removes its worktree after `MERGED` or `STOPPED` |

This page is for the CTO/CEO. The developer works from [developer](../developer/SKILL.md). A developer bot does the job
through its own agents; you start one yourself only when no bot has the role
([who holds what](../bot-orchestration/SKILL.md#delegate-a-bots-job-to-that-bot)). Read `ORCA skills get orchestration`
before the first message; [who gets what](references/orchestration.md) lists every message. Questions follow
[the asking rule](../principles/references/never-block-on-the-human.md). A full run: [example](references/example.md).

`<github skill>` is the folder `github` beside this one, or `<prefix>-github` in an install whose folders carry a prefix.
`@PLUGIN@-work` not found? Run `python3 <github skill>/scripts/work.py` with the same words.

**Say so and ask the owner; do not switch silently** when the request names quick but a boundary, a schema or a contract
is still open, or the work is `hard`, a race, security, `risk:money-path` or code nobody here understands. The same when a
developer reports the work bigger than its issue.

## 1. Write the issues

One `package` issue per PR, split as [write-issue](../write-issue/references/kinds.md#split-a-problem-into-packages) says.
Three things are special here:

- **The `Done when` is the only check.** It proves the outcome with the issue's unit and functional tests.
- **There is no plan, so you write the rules of risky logic** (amounts, limits, state changes, retries, permissions) in
  `Notes` ([logic-proof](../logic-proof/SKILL.md)). A rule or a shared contract you cannot write is an open design
  question: ask.
- **The header line `Pipeline: quick`** goes right after `Priority:`, before the first `## ` heading
  ([the quick line](../write-issue/references/catalog.md#the-quick-line-pipeline-quick-only-from-playbook-quick)). Only
  this playbook writes it, and only because the owner named it; without it the merge is refused.

Run the gate on each: `python3 <github skill>/scripts/issue_gate.py issue <n> --repo <owner>/<repo>`. The team's own issues
pass ([merge rules](../github/references/pull-requests.md#merge-rules)). Only one it refuses **as not approved**, such as
an outsider's, waits for the owner. Send them one message with each link, your recommendation and this line, which you
never post yourself:

```bash
gh issue comment <number> -R <owner>/<repo> --body "Accepted by owner."
```

## 2. Send them

One [handoff](assets/example/developer-brief.md) per allowed issue, with your return address; your own agent gets an
[agent brief](assets/example/agent-brief.md). All of wave 1 goes out together, a later wave only when the PRs it depends
on are **merged**. Then end your turn.

## 3. What the developer does

One issue, one worktree, one PR, with the [developer](../developer/SKILL.md) skill. Run the issue's `Done when` on the
committed head **before opening the PR**, except what [its CI runs](../build-slot/SKILL.md#steps): that is green before you
report. Nobody runs either again. Two things differ from a reviewed pipeline:

- **The worktree stays** until `MERGED` or `STOPPED`: a red check or a rebase needs it.
- **The report gives the full head SHA**, because you merge exactly that one: `PR READY` or `PR BLOCKED`, with the issue,
  the PR, the `Done when` result, the check state and what was not done ([example](assets/example/return-report.md)). A
  developer bot verifies the head before it sends this.

## 4. Merge, or send it back

**There is no check of the code.** Do not read the diff or run the PR's commands. Read and obey the project's
[business rules](../principles/references/business-rules.md); a project that keeps the merge for a person, or asks for a
review, wins. Then, with the SHA the developer reported:

```bash
@PLUGIN@-work merge <pr> --repo <owner>/<repo> --unreviewed --head <reported sha> --dry-run     # every gate, nothing changed
@PLUGIN@-work merge <pr> --repo <owner>/<repo> --unreviewed --head <reported sha>
```

**The script cannot know which head was reported:** take it from the report, never from the live PR. The command refuses a
PR that anybody judged or stopped (it belongs to build or ship), a linked issue without `Pipeline: quick`, an issue the
[merge rules](../github/references/pull-requests.md#merge-rules) refuse, a money path, a red required check, a branch behind
`main` or in conflict, and any other head. It rebases exactly that head, deletes the remote branch, and confirms that the
PR is `MERGED` and its issue `CLOSED`. A `REFUSED` line is never overridden, by hand or with `--admin`.

| Found | Do |
|---|---|
| everything allows it | merge that SHA |
| a red required check, behind `main` or in conflict | return it to the same developer; its new head is reported and checked again |
| a head other than the reported one | ask the developer for a new report |
| the gate refuses, or 3 returns are used | stop (step 5) |
| `risk:money-path` | never auto-merged: ask a person to merge, and stop (step 5) |

**A return is posted on the PR first**, so that the count survives a resumed run. The mechanical reason goes under
`Blocking`, then `Gate` and `Residual` ([example](assets/example/returned.md)):

```text
Returned by CTO (<name>). PR #<n> at <head sha>. Return <k> of 3.
```

Check it with `python3 <github skill>/scripts/pr_loop.py decide --pr <n> --repo <owner>/<repo> --body-file returned.md`. It
refuses a fourth return. **One return is free:** a clean rebase needed only because another quick PR of this run,
`#<m>`, merged after this PR's latest report or return. Its line ends `Rebase after #<m>.` instead of the count, once per
`#<m>`; an older merge counts. A return judges nothing, so the merge still holds afterwards.

**After a confirmed merge** post the [merge comment](assets/example/merge.md), send
[`MERGED`](assets/example/cleanup-merged.md), and send what waited for it. Merge one PR at a time: the next may now be
behind. When every child is merged, run the parent's `Done when` on `main`, post a `close` comment and close it. The owner
gets one report: what was merged, what was stopped and why, and that nobody reviewed the code.

## 5. Stop

When the gate refuses, a person has to merge, the developer is blocked, 3 returns are used or the owner cancels:

1. Post `Stopped by CTO (<name>). PR #<n> at <sha>.` with the reason under `Blocking` and what a person has to decide under
   `Residual` ([example](assets/example/stopped.md)), and `Status: blocked` on the issue with its link.
2. Send [`STOPPED`](assets/example/cleanup-stopped.md). The developer pushes what is not on GitHub yet, then cleans up.
3. **The PR, its branch and the issue stay open.** What depends on it is not sent; the rest goes on. Tell the owner why it
   stopped and what is left, for example `playbook-ship`.

## 6. Remove the worktree

The developer, after `MERGED` or `STOPPED`, without asking anyone
([rule](../reviewer/references/fix-loop.md#remove-your-worktree)):

```bash
python3 <github skill>/scripts/pr_loop.py can-remove --worktree <path> --pr <n> --repo <owner>/<repo>
ORCA worktree rm --worktree path:<path>
```

Refused: keep it and fix the reason. Never `--force` or `--delete-branch`. An agent inside it reports first and removes it as
its last command. Cancelled before a PR: push the branch, then run `can-remove` without `--pr`. You confirm that it is
gone (`ORCA worktree ps`); if its developer cannot finish, run the same two commands yourself.

## A resumed run

Read the host, not your memory: `pr_loop.py state --pr <n> --repo <owner>/<repo>` shows the head and the returns used.

| For each issue | Next |
|---|---|
| no PR | send it when what it depends on is merged |
| a PR, no report for its head | the developer is working |
| a PR and a report for its head | step 4 |
| merged, or `Stopped by` | the worktree goes (step 6); when all are merged, close the parent |
| closed without a merge or a `Stopped` | keep the branch and the worktree; tell the owner |
