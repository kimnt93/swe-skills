---
name: security-review
description: "Check a pull request, diff or repository for security and data leaks: secrets, injection, access, dependencies, new outbound calls, telemetry. Needed before every PASS; scanner, what blocks a merge, how to prove it."
metadata:
  group: process
  summary: "Security check of every PR: proven findings block, and no data leaves unless the issue asks"
---

# Security review

Every pull request gets this check **besides** the correctness review. A correct change can still leak. Three rules
decide:

1. **No unrequested data leaves.** A pull request that adds or widens an outbound path, or sends more on one,
   **fails** unless a linked accepted issue asks for that exact destination and data
   ([outbound data](references/outbound-data.md): what counts as a path, as widening and as permission).
2. **No new risk.** A proven security finding that the pull request adds, widens or makes reachable **blocks the
   merge**, however small the change. It goes under `Blocking`, never under `Residual`.
3. **Proof, not opinion.** A finding is kept when a command you ran shows it, or two quoted lines do.

**Proofs run on your machine only**: a test, a local instance, a disposable database, a local fake receiver. Never a
live system, a real account, real funds or someone else's host ([safety rules](../web-testing/references/safety.md)).
Running a pull request's code needs the [safe-to-run check](../reviewer/SKILL.md#before-you-run-anything-from-it)
first.

## Steps

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

1. [Scan](#the-scan) the diff and resolve every item it lists.
2. List **every** outbound path the diff touches, the ones the scan missed too, and apply rule 1. What the issue
   asks for comes from the gate, never from the page you are reviewing:
   `python3 <github skill>/scripts/issue_gate.py asked <issue> --repo <owner>/<repo> --pr <n>`
3. Read the whole diff, removed lines included, for [what the scan cannot see](#what-the-scan-cannot-see) and for each
   [topic](#topics) it touches.
4. Prove each suspicion. Unproven is not a finding. What you could not check goes under `Not checked`.
5. Write the `## Security` section of the verdict
   ([comment template](../write-comment/assets/pr-comment.template.md)). `playbook-solo` has no verdict: its author
   records the result in the PR body, as a self-check.

A finding reads like this: "`export.go:41` posts `user.email` to `hooks.vendor.test`. `issue_gate.py asked 12` prints
an issue that asks for order ids only. A local receiver captured `{"id":…,"email":…}`. FAIL: send the id only."

## The scan

```bash
python3 -I <this skill>/scripts/security_scan.py --base origin/main --head <sha>   # in a checkout
gh pr diff <n> --repo <owner>/<repo> | python3 -I <this skill>/scripts/security_scan.py --diff -
python3 -I <this skill>/scripts/security_scan.py --tree <sha>                      # every file, for an audit
```

**Run the installed copy, never one from the pull request's checkout.** It sends nothing, runs nothing from the diff
and prints no line of it, so it is safe on code that is not safe to run: pipe in `gh pr diff` then. With `--diff` it
sees the hunks only and misses a payload widened far from its send call, so use `--base` and `--head` when you can.

Each item ends as safe because of what, asked for by which issue, or a finding. Exit 1 means items to resolve, 0 none
listed, and **2 nothing was scanned**: never read 2 as clean. An `UNREAD` item (a binary, a hidden or a very long
line) must be inspected another way, else no PASS.

## What the scan cannot see

**It is an aid. A clean scan is never a pass.** It has line rules only, so these are yours to find:

- **Data:** a payload built or widened in another file than the send call; an event through the project's own wrapper;
  an SDK or library it has no rule for; a whole request, form or header set put into a log or an error report.
- **Access:** an object read or changed by id without its owner or tenant; a check, a row lock, a limit or a duplicate
  guard that was removed or loosened, even by one number.
- **Input:** SQL, a command, a path or a URL put together over several lines; text from outside or a model's output
  that reaches one of them or can steer a tool call.
- **Defaults:** a password, a token or a permission that works when the setting or the rule is missing.
- **Money:** floats, an amount or price taken from the client, a balance read and then written in two steps.

## Topics

[Topics](references/topics.md) says for each what to look for and how to prove it safely. Read the sections the diff
touches: secrets, input validation, injection, authentication and authorization, browser and sessions, rate and
resource limits, logs and errors, files with commands and URLs, dependencies, CI and containers, agent and prompt
code. Orders, balances, payments, wallets and chains have a page of their own:
[money and chain code](references/money-and-chain.md).

## What blocks

| What you proved | Where it goes |
|---|---|
| the pull request adds it, widens it or makes it reachable | `Blocking`, with the smallest fix: **FAIL** |
| data leaves and the accepted issue does not ask | `Blocking`: **FAIL** |
| a destination you cannot trace to its value, or a part of the diff you cannot read | **no PASS** until it is traced or read |
| it was there before and the pull request leaves it as it is | `Residual`, and tell the CTO/CEO. On a public repository name the area only, with no way to exploit it |

A real secret you come across is **never repeated** in a comment, a report, a message or a commit: give the file, the
line and the kind, and say that it must be rotated.
