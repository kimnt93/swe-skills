# github

You get every Git and GitHub step done one way, signed with the agent's name and checked afterwards.

**Use it when:** an agent commits, pushes, rebases, opens or updates a pull request, answers a review or closes an issue. The text of an issue comes from `write-issue`, that of a comment from `write-comment`.

**Ask for it like this:** "Commit these changes and push the branch" or "Rebase this branch on main and push it again", or run `/swe:github`.

**In this folder:**
- `scripts/work.py`: one command to start an issue, submit it, merge its pull request or give a task to an agent.
- `scripts/agent_identity.py`: puts the agent's name on commits and texts.
- `scripts/issue_gate.py`: says whether an issue may be worked on and whether a pull request may be merged.
- `scripts/pr_lint.py`: checks the branch, title, text, size and files of a pull request.
- `scripts/pr_loop.py`: holds the rules for review rounds and merging. `scripts/calls.py`: code that the other scripts share.
- `references/`: the pages for each step. `assets/`: the merge rules as a file, and the comment with which an owner accepts an issue.
