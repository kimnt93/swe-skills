# Example: one problem, two issues, merged without a check

The request: "`/@PLUGIN@:playbook-quick` users misread order times, because the list shows them in the server's zone". It
names quick, so quick runs. It needs an API change and a web change, with one contract between them. `CTO (example)`
and `Developer (example)` are bots. The project, files, numbers and names are made up.

| Step | Who | What | File |
|---|---|---|---|
| 1 | CTO/CEO | creates the parent and two issues; the contract is in both | [parent](../assets/example/parent.md), [API issue](../assets/example/issue-api.md), [web issue](../assets/example/issue-web.md) |
| 2 | CTO/CEO | runs the gate on both: allowed, opened by an account with write access; sends wave 1 (API); ends the turn | [brief](../assets/example/developer-brief.md) (the web one; the API one is alike) |
| 3 | Developer | builds, runs what CI does not run of the `Done when` on the committed head, opens the PR, waits for its checks, sends it back with the full head SHA | [PR body](../assets/example/pr.md), [return report](../assets/example/return-report.md) |
| 4 | CTO/CEO | without reading the diff: `@PLUGIN@-work merge 54 --unreviewed --head 4f2c9a1d8b7e6c5a4f3e2d1c0b9a8f7e6d5c4b3a`, the head from the report; every gate says `ok`, and it merges and **confirms** | [merge comment](../assets/example/merge.md) |
| 6 | CTO/CEO, Developer | says `MERGED`; the developer checks and removes its worktree; the CTO confirms it is gone | [message](../assets/example/cleanup-merged.md), [report](../assets/example/cleanup-report.md) |

The API PR (`ORD-01`, #53) goes through steps 3 to 6 first; the web issue is sent only after it merges. The files show the
web PR, #54. With no developer bot, step 2 starts the CTO's own agent with an
[agent brief](../assets/example/agent-brief.md), which reports with `worker_done`.

## If a condition had not held

| Found at step 4 | Then | File |
|---|---|---|
| PR #54 behind `main` because another quick PR of this run, #55, merged after #54's report | the CTO posts the free return `Rebase after #55.` and sends it back to the same developer, who rebases and reports the new head; step 4 runs again on it | [return](../assets/example/returned.md), [rebase](../assets/example/rebase.md) |
| a required check still red after `Return 3 of 3` | `decide` refuses a fourth return: the CTO posts `Stopped by CTO` with that reason and reports to the owner | [stopped](../assets/example/stopped.md) |
| the gate refuses: #52 closed as not planned meanwhile | the CTO posts `Stopped by CTO`, marks #52 blocked, sends `STOPPED`; the developer pushes anything left and removes the worktree; the PR and branch stay | [stopped](../assets/example/stopped.md), [message](../assets/example/cleanup-stopped.md) |

## The result

```text
#50  ORD-00: Epic — Order times in the user's zone     closed
  #51  ORD-01 (wave 1)   PR #53 merged after checks    closed
  #52  ORD-02 (wave 2)   PR #54 merged after checks    closed
worktrees: ord-01 and ord-02 removed; nobody reviewed the code
```
