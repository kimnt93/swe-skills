# Example: the order screens, designed, accepted and merged

The owner asks the CEO bot: "design the order screens for the support team; the API does not exist yet". It asks for
a design, so the CEO uses this playbook. `CEO (example)`, `Designer (example)` and `Reviewer (example)` sign the texts
of each role. The repository, numbers and names are made up. The commands
of every message are in [bot-orchestration](../../bot-orchestration/references/commands.md).

| # | Step | Who | What | File |
|---|---|---|---|---|
| 1 | 1 | CEO | writes the design card `ORD-10` on the design repository and creates #12 | [card](../assets/example/card.md) |
| 2 | 1 | CEO | sends it to the designer bot; ends its turn | [designer brief](../assets/example/designer-brief.md) |
| 3 | 2 | Designer | its agent designs both screens, every state at 3 widths, and opens PR #13 | [agent brief](../assets/example/agent-brief.md), [design PR](../assets/example/pr.md) |
| 4 | 2 | Designer | verifies the head, runs the browse pass, reports version 1 | [return report](../assets/example/return-report.md) |
| 5 | 3 | CEO, owner | the owner looks at version 1 and asks for a calmer list and a bigger total; the CEO posts it on #12 | a reply comment on #12 |
| 6 | 3 | Designer | version 2 on the same PR: only those changes; the browse diff shows which states moved | the PR's change list |
| 7 | 4 | CEO | the owner accepts version 2; the CEO records it on #12 with its SHA | [acceptance](../assets/example/acceptance.md) |
| 8 | 5 | Reviewer | judges PR #13 at that SHA: checks, outbound data, the head is the accepted one; PASS | a `Verdict: PASS` comment |
| 9 | 6 | CEO | `@PLUGIN@-work merge 13`: every gate says `ok`, at the accepted head `7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f`; tells the designer `MERGED` | [merge](../assets/example/merge.md) |
| 10 | 6 | CEO | starts `playbook-build`: a card that names the design repository, the merged commit, the screens, the contract and its gap, the web and phone apps | a planning card on the product repository |

With no designer bot, step 2 starts the CEO's own agent in a new worktree of the design repository with the
[agent brief](../assets/example/agent-brief.md).

**A commit after the acceptance:** the designer pushed a fix to version 2 after step 7. The head is no longer the
accepted one: the reviewer does not judge it, the CEO shows version 3 to the owner, and step 7 repeats with the new SHA.

**A FAIL:** the reviewer finds a font loaded from a remote host. The verdict goes to the designer, version 3 serves it
from the repository, the owner sees that nothing moved in the screenshots and accepts version 3, and the reviewer
judges that head.
