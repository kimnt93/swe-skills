# The review and fix loop

For `playbook-build` and `playbook-ship`: **the reviewer reviews, fixes what it found, and passes the result.**
Nobody else checks the reviewer's own fixes before they reach `main`. That is why the limits here are strict and the PASS
names every commit the reviewer pushed.

```text
review head ─► no finding ─────────────────────────────► Verdict: PASS (names your commits)
     ▲    └─► findings, rounds left ─► Verdict: FAIL Round k of 3 ─► fix ─► push ─► fix comment ─┐
     └───────────────────────────────────────────────────────────────────────────────────────────┘
          └─► findings after round 3, or a stop reason ─► Stopped by reviewer
```

## Before the first review

All must hold; if one does not, change nothing and report it:

- `python3 <github skill>/scripts/issue_gate.py pr <n> --repo <owner>/<repo>` allows it. Never fix work for an issue that is done,
  not planned, duplicate or not approved.
- You wrote none of the pull request.
- Its code is [safe to run](../SKILL.md#before-you-run-anything-from-it), so it is on a branch of this repository.
- Nobody else is working on the branch: its developer has handed it over, and no worktree of another agent is changing
  it (`ORCA worktree ps`).

**Your own worktree**, on your own local branch that tracks the PR's branch:

```bash
git fetch origin <pr branch>
ORCA worktree create --repo <repo> --name review-pr-<n> --branch review/pr-<n> --base-branch origin/<pr branch>
```

## Each turn

1. Where the loop stands: `python3 <github skill>/scripts/pr_loop.py state --pr <n> --repo <owner>/<repo>`.
2. [Review](../SKILL.md#steps) the whole head, your earlier fixes included, the
   [security and outbound-data check](../SKILL.md#security-and-outbound-data) too: a fix is new code, and the scan runs
   again on the new head.
3. **No finding:** post the PASS ([below](#the-pass)).
4. **Findings, rounds left:** post `Verdict: FAIL at <sha>. Round <k> of 3.` **before** you change anything, with every
   finding you have. Check it first:
   `python3 <github skill>/scripts/pr_loop.py decide --pr <n> --repo <owner>/<repo> --body-file verdict.md`.
5. Fix: a failing test first when there is code, then the smallest change. Commit under your name
   (`python3 <github skill>/scripts/agent_identity.py git --author "<you>" -- commit ...`), run the tests of what you fixed on
   that commit, then `git push origin HEAD:<pr branch>`: CI runs the full check of the new head.
6. Post the `fix` comment (`Fixed in <sha>:`, one line per finding, `New head:`) and go to 1.

**At most 3 rounds**, so at most 3 fixes and 4 reviews. The count includes any earlier `Changes required` decision on
this PR, and never resets.

## What a fix may touch

- Only the findings you posted, in the files the issue owns.
- The fix for an outbound path no issue asks for is to **remove it**. If the change needs it, that is the owner's call
  on the issue: stop.
- **Never make your own check easier:** do not delete, skip or weaken a test, check or lint rule to get a PASS. If a test
  is itself wrong, say so as a finding, and keep it testing the goal.
- Never edit the issue, widen the scope or add a dependency the issue does not allow.

## Stop at once

Post `Stopped` without using more rounds when a fix needs a file outside the owned list, a design decision or a changed
goal; when you cannot push; when a linked issue becomes done, not planned or duplicate; or when someone else pushes to
the branch while you work.

## Behind `main`

`python3 <github skill>/scripts/agent_identity.py git --author "<you>" -- rebase origin/main`, then
`git push --force-with-lease=<pr branch>:<old head> origin HEAD:<pr branch>`. Allowed only because the branch was handed
to you. A rebase keeps each commit's author. It is not a round, and **the new head needs a new verdict**. Resolve a
conflict as [developer](../../developer/SKILL.md#keep-it-mergeable) says; one outside the owned files is a stop.

## The PASS

`Verdict: PASS at <40-character sha>` with Verified, Security (of this head), Gate and Residual. If you pushed any commit, `Residual` **names each
one** by its short SHA, so whoever relies on your verdict sees what had a single pair of eyes:

```text
## Residual
- pushed by the reviewer and checked by nobody else: 4f2c9a1, 9b8a7c6
```

`pr_loop.py decide` refuses a PASS that leaves one out, that the pull request's writer signed, or whose
[security section](../SKILL.md#security-and-outbound-data) is missing or does not pass. With `pr_lint.py`, add
`--also-author "<you>"`.

## Stopped

`Stopped by reviewer (<name>). PR #<n> at <40-character sha>.` is the final feedback: one `Blocking` section per thing
still wrong with its smallest fix, the `Gate` output, and under `Residual` what a person has to decide. Then post
`Status: blocked` on the issue with the link. **The PR stays open, its branch stays on GitHub, the issue stays open.**
Restarting is the human's decision. Push anything left, then
[remove your worktree](#remove-your-worktree).

## Remove your worktree

**Removing your own worktree once its work is done is standing approval. Never ask the owner, the CTO/CEO or anyone**,
and it is not "deleting data": `can-remove` is the only gate. Done means the PR is merged (confirmed on GitHub), or
closed or `Stopped`, or handed over (`--handover`), or the job was cancelled after its branch was pushed.

```bash
python3 <github skill>/scripts/pr_loop.py can-remove --worktree <path> --pr <n> --repo <owner>/<repo>
ORCA worktree rm --worktree path:<path>
```

Allowed: remove it at once; ignored files (build output, local settings) go with it, so copy out first what you still
need. Refused: keep it, fix the reason (push what is missing), check again. Never `--force` or
`--delete-branch`. A worker running inside the worktree reports first and removes it as its last command. A check
directory (`git worktree remove <check dir>`) is removed the same way, without a question. With the worktree goes every
folder that you made for the same work elsewhere: a `CARGO_TARGET_DIR`, a `TMPDIR`, a check directory. Another agent's
worktree is not covered: leave it.
