---
name: playbook-ship
description: "Ship, finish or land one existing pull request, such as one that playbook-quick stopped: review it, fix what is found, merge it and close its issue, or stop it. For a review that only comments use playbook-review."
metadata:
  group: start
  summary: "Ship: review a PR, fix and re-review (3 rounds), merge it and close its issue, or stop"
---

# Playbook: Ship

A pull request goes in; it ends **merged with its issue closed**, or **stopped** with final feedback. A full run:
[example](references/example.md).

**You are the reviewer:** you review, fix and merge. A reviewer **bot** gives the review and the fixes to its own agent,
checks the result, and **merges itself**; a single agent a person asked directly does all of it. Asking for this playbook
gives you the merge of this PR. If you wrote any of it, you cannot ship it: tell whoever asked, and the bot gives it to a
reviewer that wrote none of it. A project whose rules reserve the merge for a person wins.

Your own fixes are **checked by nobody else** before `main`. The PASS names them. A bot that has a reviewer bot beside it
[delegates](../bot-orchestration/SKILL.md#delegate-a-bots-job-to-that-bot) the whole playbook to it.

**Asking** follows [the asking rule](../principles/references/never-block-on-the-human.md); the stops this playbook
names stay.

`<github skill>` is the folder `github` beside this one, or `<prefix>-github` in an install whose folders carry a prefix.
`@PLUGIN@-work` not found? Run `python3 <github skill>/scripts/work.py` with the same words.

## 1. Check that it may be shipped

```bash
gh pr view <n> --repo <owner>/<repo> --json state,isDraft,headRefName,headRefOid,labels,body,closingIssuesReferences
python3 <github skill>/scripts/issue_gate.py pr <n> --repo <owner>/<repo>
```

| Found | Do |
|---|---|
| merged, closed or a draft | report it; change nothing |
| the gate refuses (no linked issue, not approved, done, not planned, duplicate) | change nothing; report the reason and, if approval is all that is missing, the owner's [acceptance comment](../github/references/issues.md#before-any-work) as one line for any shell: `gh issue comment <number> -R <owner>/<repo> --body "Accepted by owner."` |
| a fork or an outside contributor | do not run or fix it; suggest `playbook-review` and ask the human |
| you wrote some of it, or its author is still working on it | stop and tell whoever asked: a reviewer that wrote none of it ships it, after the handover |
| `risk:money-path` | review and fix, but **do not merge**: after the PASS, ask the human |

## 2. Review and fix until PASS

Every review turn includes the [security and outbound-data check](../reviewer/SKILL.md#security-and-outbound-data):
the verdict has its `## Security` section, a proven finding or a path no accepted issue asks for is a FAIL, and
`can-merge` refuses a PASS without it.

Follow the [review and fix loop](../reviewer/references/fix-loop.md): your own worktree on the PR branch, a
`FAIL ... Round k of 3.` before each fix, **at most 3 rounds**, then PASS or `Stopped by reviewer`. A first review with no
finding goes straight to the PASS. When the linked issue comes from an accepted plan, check the code
[against that plan](../reviewer/SKILL.md#against-the-accepted-plan) too. Risky logic also gets the
[check of its rules](../reviewer/SKILL.md#risky-logic) (the `logic-proof` skill), which adds no merge condition; after a
fix, run its gate again on the new head.

## 3. Merge and confirm

Read and obey the project's [business rules](../principles/references/business-rules.md) first.
Then:

```bash
@PLUGIN@-work merge <pr> --repo <owner>/<repo> --dry-run     # every gate, nothing changed
@PLUGIN@-work merge <pr> --repo <owner>/<repo>
```

It merges only when every gate allows it: your PASS on the PR's current head (`can-merge`), the merge rules, the required
checks, not behind `main`, no conflict, no `risk:money-path`. It rebases exactly that head, deletes the remote branch, and
confirms that the PR is `MERGED` and its issue `CLOSED`. `REFUSED` means no merge, by hand or with `--admin` either. Behind
`main`: [rebase](../reviewer/references/fix-loop.md#behind-main) and review the new head.

Then post the `merge` comment on the PR (`Merged by reviewer (<name>) at <sha> after PASS.`). The issue closes through the
PR's `Closes #N`. If it stayed open and the PR said `Closes`, close it with a `close` comment that links the merge. An
issue linked with `Refs` is partial work: **leave it open**.

## 4. Clean up

[Remove your worktree](../reviewer/references/fix-loop.md#remove-your-worktree) without asking, after the confirmed merge or
the stop. Report the PR, the rounds used, **the commits you pushed that nobody else checked**, and what is left.

## Never

- Ship a PR you wrote, one the merge rules refuse, or auto-merge a money path.
- Fix before posting the finding, ask for a fourth round, or weaken a check to pass.
- Merge a head you did not pass, with a red or missing required check, or with an admin override.
- Pass a head without the security check, or one that sends data no accepted issue asks for.
