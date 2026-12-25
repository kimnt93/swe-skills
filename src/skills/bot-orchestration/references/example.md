# Example: CEO bot → developer bot → agents → PR → CEO bot

Two issues from one problem, both allowed by the merge rules. `CEO (example)` and `Developer (example)` are bots; A and B are agents the
developer bot starts. Project, numbers and names are made up.

| # | From → to | What | Message |
|---|---|---|---|
| 1 | CEO bot → developer bot | delegates issue #52, ends its turn | [delegate](../assets/example/delegate.md) |
| 2 | developer bot → agent A | rates it `medium`, creates the worktree, briefs an agent on the `medium` row of the agent table; ends its turn | [agent brief](../assets/example/agent-brief.md) |
| 3 | agent A → developer bot | reports once | [agent report](../assets/example/agent-report.md) |
| 4 | developer bot | sees the PR's checks green on that head, runs the evidence command for the rest, reads the diff | |
| 5 | developer bot → CEO bot | status, ends its turn | [bot report](../assets/example/bot-report.md) |
| 6 | CEO bot | continues its playbook: hands the PR to the reviewer bot (`build`, the default), or checks the mechanical merge conditions and merges (`quick`) | |

A second issue, if independent, goes to **agent B** in its own worktree at step 2. A and B never hear of each other. If B
needs something A found, the developer bot reads A's report and writes it into B's brief.

**Blocked** works the same way with `PR BLOCKED` or `BLOCKED`, the evidence in `Result` and the one thing needed in
`Needs`.
