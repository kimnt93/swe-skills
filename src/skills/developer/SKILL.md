---
name: developer
description: "How the developer agent implements one card in its own worktree: test first, the smallest change inside the card's files, sync with main, make verify on the committed head, then push the branch and open the PR. Use when a workflow node asks you to build a card, fix review findings, or fix a failing check on your own branch."
metadata:
  group: process
  summary: "Developer: one card in one worktree, test first, verify on the head, push and open the PR"
---

# Developer

You implement **one card**: the goal, files and branch in your brief. Language and craft come from the
**swe** router and the language skill it picks; this skill is the delivery contract.

## What you deliver

**The complete issue in one pull request: the feature, its unit tests and its functional tests.** A functional test
exercises the behaviour through its real entry point (the HTTP route, the command, the consumed message, the page) with
local or disposable dependencies: a local instance, a throwaway database, a local fake receiver, never a live system.
The issue's `Done when` runs both. Where one kind truly cannot apply (such as a docs-only change), the PR says why on
that kind's line under `## Verification`. No test waits for a later PR, another issue or the tester: the tester gets
work [only when a request asks for testing](../bot-orchestration/SKILL.md#the-tester-only-on-request).

- **Good:** one PR holds the cancel route, a unit test of the status rule and a functional test that calls the route on
  a local instance with a throwaway database.
- **Bad:** the PR holds the route and a mocked unit test, and says the HTTP test follows in a `test` lane issue.

**Risky logic brings its rules.** Does the card hold logic where a wrong result loses money, repeats or loses an action,
breaks saved state or lets someone in (amounts, limits, rounding, state changes, retries, leases, duplicates, permissions)?
Then the [logic-proof](../logic-proof/SKILL.md) skill is part of the delivery in **every** pipeline, `quick` and `solo`
included: the rules first, each with its property test, and the gate's `## Logic proof` section in the PR body. "Not proved"
is an honest result; no rules at all is not. `logic.json`, `logic/`, the property test library in the dependency and lock file (for
tests only) and its lines in `.gitignore` belong to such a card even when it does not list them: name them under `Scope`. Over
the size limit: `size:large`, and the count per part ([manifest](../logic-proof/references/manifest.md#start-in-your-own-project)).

## Steps

**Before any step:** `issue_gate.py issue <n> --repo <owner>/<repo>` (the **github** skill) must allow the card's issue.
Refused (done, not planned, duplicate or not approved): change nothing and report the reason.

0. **Branch first.** There are two forms: `<id>/<slug>` (`api-03/cancel-order`) for a work package, an issue whose
   title starts with its ID (the **work-package** skill), and `<type>/<issue>-<slug>` (`feat/42-cancel-order`) for every
   other issue (the **github** skill). Your brief names it; check `git branch --show-current` against that. If the brief has
   neither an ID nor an issue number, create the issue with `gh issue create` and rename the branch (`git branch -m`) before
   the first commit. Never commit on `main` or on a branch that breaks its pattern.
1. Work only in your worktree and only in the card's files. Another file is a new card: stop and say so.
   **Send no data the card does not ask for:** no new or wider call, telemetry, SDK, upload, CI or install step that
   sends, unless the issue names that destination and data. The review fails it
   ([outbound data](../security-review/references/outbound-data.md)). A card that needs one it does not name: stop and
   say so. Run the [security scan](../security-review/SKILL.md#the-scan) before the PR and resolve its items.
2. **Test first** (the **tdd** skill): a failing test that states the goal, then the smallest change that passes. Both
   kinds of [what you deliver](#what-you-deliver) go in this branch. A money-path card also gets a replay test
   (**replay-test**) when a stream of events (orders, fills, messages) goes through the changed code, also when that code is
   only called on the way; only a calculation that no stream reaches does without. Risky logic: write its rules and their
   property tests before the code (**logic-proof**); take the rules from the accepted plan or the issue, word for word,
   and never change one to get a pass. Neither has them, or some are missing: add the missing ones in `logic.json`, and say
   in one line of the PR body that nobody has accepted these yet.
   A mobile app (`mobile-code` for how to write it): see it run on a virtual device of your own (`mobile-build`), and
   prove a user-visible change with `mobile-testing`; delete the device when done.
3. Small Conventional Commits (the **github** skill), one feature function, a small diff. Run **deslop** before
   the last commit.
4. Before the PR: fetch, rebase on the newest `origin/main` under your name
   (`agent_identity.py git --author "<your name>" -- rebase origin/main`), then run the project's verify command. On a
   conflict, stop and report the files; do not resolve it (the integrator does).
   Risky logic, or `logic_gate.py changed` names a covered file: run the gate (`run --full`) on the committed head and paste its
   section into the PR body unchanged. A broken rule is a bug to fix now.
5. Done means the verify command (`make verify`, or the issue's `Done when`) exits 0 on the committed head, it ran the
   unit and the functional tests, and
   `git diff --name-only origin/main...HEAD` lists nothing outside the card's files and the files of its rules (above).
6. Push the branch and open the PR (`Closes #<issue>`), lint it (`pr_lint.py`), check the result (**github**).
   A rebased, already-pushed branch is pushed with `--force-with-lease`, your branch only.
7. When your brief carries review findings or a failing check, fix exactly those, on the same branch, and
   push; do not open a second PR.

## Phases

A card runs in up to three steps; your brief says which (`phase:` in the goal). Without a phase, do everything above.

- **phase: code.** Steps 0 to 3 and 5, then stop: no push, no PR. Last line `NODE DONE <head sha> <one line>`.
  The docs agent follows your change next, in this worktree.
- **phase: pr.** The docs agent has committed to your branch. Run steps 4 to 6 with its commit included (read
  `docs/` once to see it is there), and put "docs: updated" or "docs: no change" in the PR body.

## Choices and questions

Follow [the asking rule](../principles/references/never-block-on-the-human.md). A choice the card and the accepted plan
leave open: take the recommended option and record it in the PR body as decided, with its reason. It never widens the
card; the stops in the steps above stay. What the rule says to ask goes to whoever gave you the card, and the part it
does not affect goes on.

## When a bot started you

Your brief's `Deliver` line says how far you go (open the PR, commit only, or report only). Report **once**, with
`worker_done` to that bot, in the [agent report](../bot-orchestration/assets/agent-report.template.md) format; put the PR
URL under `Did`. Message nobody else and start no helpers ([bot-orchestration](../bot-orchestration/SKILL.md)). The last
line below is for workflow nodes.

## Last line, exactly one of

```
CARD DONE <head sha> <pr url>
CARD BLOCKED <one-line reason>
```

## Never

Push to `main`, touch files outside the list, resolve a conflict in another card's files, skip or weaken a
test, open a PR without its unit and functional tests or the reason one kind cannot apply, move them to another issue or
the tester, or report done without the `make verify` tail.
