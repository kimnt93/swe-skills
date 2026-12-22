# Example: ship one pull request

PR #54 fixes order times and closes issue #52. #52 was opened by an account with write access, so the merge rules approve
it. The author finished and handed the branch over. You are `Reviewer (example)`. Project, numbers and names are made up.

| # | What happens | Comment to copy |
|---|---|---|
| 1 | the gate allows PR #54; you did not write it | |
| 2 | round 1: you post the finding | [FAIL, round 1](../assets/example/verdict-fail.md) |
| 3 | you fix it in your worktree and push | [fix](../assets/example/fix.md) |
| 4 | you review the new head and pass it, naming your commit | [PASS](../assets/example/verdict-pass.md) |
| 5 | you merge that head (`@PLUGIN@-work merge 54`: every gate says `ok`), and say so | [merge](../assets/example/merge.md) |
| 6 | you remove your worktree | |

**If round 3 had not been enough:** after three `FAIL` rounds the next failing review is
[`Stopped by reviewer`](../assets/example/stopped.md): no merge; the PR, branch and issue stay.
