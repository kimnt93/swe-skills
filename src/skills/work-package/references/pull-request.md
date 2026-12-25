# Branch, commits, pull request

## Branch

`<id-lowercase>/<slug>`: `api-03/cancel-order`. The slug is 1 to 6 lowercase words joined by hyphens. Branch from the newest
`main` (after the packages this one depends on have merged). One package, one branch, one worktree.

## Commits

`<type>(<id-lowercase>): <summary>`, small and ordered. Types: `feat fix refactor perf test docs chore ci build`.
Summary in the imperative, at most 72 characters, no trailing period. Commit with the `github` skill's `agent_identity.py git` so your agent name is the author and committer. Commit early and push: an agent that stops
(quota, crash) must have left its work on the remote.

## Pull request

Title, shaped like a commit subject: `feat(api-03): add the cancel route`. Open it ready, to `main`, with the labels of the
issue. The body is the one [PR template](../assets/pr.template.md), the same for every pull request
([templates](../../write-issue/references/templates.md)).

Rules:

- The diff stays inside the issue's *Owned files*; a file outside that list is a finding, not a favour (say why under
  `## Scope` if the issue's owner allowed it).
- One PR is the complete issue: the feature, its unit tests and its functional tests
  ([what a developer delivers](../../developer/SKILL.md#what-you-deliver)). The `Unit tests` and `Functional tests`
  lines of `## Verification` name them with their results, or say why one kind cannot apply.
- `## Verification` is real: the commands you ran on the head, with their results, and the *Done when* commands that CI runs
  there. A claim without a command is not evidence. The full output goes in the PR comment that judges the head.
- Problems found in the spec or the card go under `## Scope`; the author does not edit the spec.
- The author **never merges**, except in `playbook-solo`, which runs only when a request names it: there the one agent
  checks and merges its own PR, and nobody else reviews it. In `playbook-build` and `playbook-ship` someone other than the author reads the diff and
  the checks of the head: the reviewer, never the CTO/CEO. In `playbook-quick` nobody does: the issue's *Done when* and
  the required checks are the only check, so the author runs what CI does not run before opening the PR. The role the playbook names
  merges, by rebase, after checks are green and the branch is not behind `main`. Their comments use the one [PR comment](../../write-comment/references/other-comments.md).
- Delete the branch after the merge. Remove the worktree without asking when its package is merged ([rule](../../reviewer/references/fix-loop.md#remove-your-worktree)).

## Check

`@PLUGIN@-work submit <issue> --repo <owner>/<repo> --name "<agent name>" --title "<title>" --body-file <pr.md>` lints all of
this before it pushes, opens the PR with the issue's labels and lints the live one
([developer](../../developer/SKILL.md#from-the-issue-to-the-pr)).
