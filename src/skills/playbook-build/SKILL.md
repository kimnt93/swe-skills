---
name: playbook-build
description: "The default for a CTO/CEO bot asked to have something built, with no playbook named: from the issue and an architect's plan to reviewed, merged PRs. For one existing PR use playbook-ship; for only a plan, playbook-plan."
metadata:
  group: start
  summary: "Build (the default): issue, architect plan, package PRs, reviewer fixes and passes, CTO merges"
---

# Playbook: Build

A request goes in; every package of its plan ends **merged** or **stopped**, and the card is closed when all are merged.
The owner reviews no code by default, so the plan carries the weight.

| Stage | Who | Does | Ends with |
|---|---|---|---|
| 1 Issue | CTO/CEO | writes the card | a planning card or an epic |
| 2 Plan | architect, then CTO/CEO | the architect posts the plan on the card and sends it back; the CTO/CEO **checks the plan against the card** | `Accepted by CTO` |
| 3 Code | CTO/CEO, then one builder per package | one issue per PR; the builder delivers it complete, with its tests, and hands it over | an open PR, green checks, no worktree |
| 4 Ship | reviewer, then CTO/CEO | the reviewer reviews against the issue and the plan and fixes what it finds; the CTO/CEO merges on its PASS | merged and confirmed, or `Stopped by reviewer` |

This page is for the CTO/CEO, which **only orchestrates**: it never plans, codes, tests, deploys or reviews, and starts no
agent for a role another bot holds ([who holds what](../bot-orchestration/SKILL.md#delegate-a-bots-job-to-that-bot)). The
others work from their own skill: the architect from [playbook-plan](../playbook-plan/SKILL.md#3-architect-analyse-and-comment-on-the-issue),
the builder from [developer](../developer/SKILL.md), the reviewer from the [fix loop](../reviewer/references/fix-loop.md).

**What this playbook trades:** the reviewer's own fixes are **checked by nobody else** before `main`. So the PASS names
them, and a `risk:money-path` PR is never auto-merged.

Read `ORCA skills get orchestration` before the first message; [who gets what](references/orchestration.md) lists every
message. Questions follow [the asking rule](../principles/references/never-block-on-the-human.md). A full run:
[example](references/example.md).

`<github skill>` is the folder `github` beside this one, or `<prefix>-github` in an install whose folders carry a prefix.
`@PLUGIN@-work` not found? Run `python3 <github skill>/scripts/work.py` with the same words.

## Where does this run stand

Read it from the host, so that a resumed run starts at the right row: the card, then each package issue, then each PR.

```bash
gh issue view <card> --repo <owner>/<repo> --comments                         # the plan, the decisions, the children
python3 <github skill>/scripts/issue_gate.py issue <n> --repo <owner>/<repo>  # each package: approved?
gh issue view <n> --repo <owner>/<repo> --json state,closedByPullRequestsReferences
python3 <github skill>/scripts/pr_loop.py state --pr <pr> --repo <owner>/<repo>
```

| On the host | Next |
|---|---|
| no card | stage 1 |
| a card, no plan comment | send it to the architect, or it is working |
| a plan with no decision, or `Changes required by` as the latest | decide, or the architect revises |
| `Accepted by` the latest plan version, no package issues | create them |
| a package the gate refuses as not approved | ask the owner; the others go on |
| an approved package, no PR | send it when all it depends on is merged and no open question of the plan holds it; else it waits |
| a PR handed over, no verdict on its head | send it to the reviewer, or it is working |
| `Verdict: PASS` on the head | merge and confirm |
| merged, issue closed | send the next wave; after the last one, close the card |
| `Stopped by reviewer` | nothing: it waits for the owner |

## 1. Issue

[playbook-plan step 1](../playbook-plan/SKILL.md#1-ctoceo-turn-the-problem-into-a-card): a `planning` card for one
outcome, an `epic` for an initiative.

## 2. Plan

[playbook-plan steps 2 to 5](../playbook-plan/SKILL.md#2-ctoceo-send-it-to-the-architect). **Do not stop at the
acceptance.** Coding starts only after it, and here the `Accepted by` comment says that the packages are built now. A
request that already has an accepted plan starts at stage 3.

## 3. Code

**Write the issues.** Each package of the plan becomes one `package` issue with the plan's ID (`<ID>a`, `<ID>b`), split
and linked as [write-issue](../write-issue/references/kinds.md#split-a-problem-into-packages) says. Each is
[complete](../developer/SKILL.md#what-you-deliver): its `Done when` runs its unit tests and its functional tests. Copy from
the plan word for word every contract it shares and every rule of risky logic, whose IDs and gate command go in the
`Done when` ([logic-proof](../logic-proof/SKILL.md)). A package that has to send data out **names the destination and the
data** before it is built; adding them after the code to make it pass is never allowed.

**Run the gate on each** (`issue_gate.py issue <n>`, as above). The team's own issues pass
([merge rules](../github/references/pull-requests.md#merge-rules)). Only one it refuses **as not approved**, such as an
outsider's, waits for the owner. Send them one message with each link, your recommendation and this line, which you never
post yourself:

```bash
gh issue comment <number> -R <owner>/<repo> --body "Accepted by owner."
```

**Send each to its builder:** the developer (a `test` lane issue too); devops for an `ops` lane issue; the tester for a
`test` lane issue [only when the request asks for testing](../bot-orchestration/SKILL.md#the-tester-only-on-request). No
bot has that role: the developer; no developer bot either: your own agent. A whole wave goes out together, and only after
what it depends on is **merged**. Then end your turn.

**The builder's bot** gives the issue to one agent, which follows the accepted plan. The bot
[verifies the report](../bot-orchestration/SKILL.md#what-a-role-bot-does-with-a-handoff) and hands the branch over to the
reviewer. Nobody is asked about the worktree; an agent inside it reports before it goes:

```bash
python3 <github skill>/scripts/pr_loop.py can-remove --worktree <path> --pr <n> --repo <owner>/<repo> --handover
ORCA worktree rm --worktree path:<path>
```

It reports `PR READY`, or `PR BLOCKED` with the evidence and its worktree kept: also when the code cannot follow the plan,
which is never a new design. Report a block and its one need to the owner; do not do the work or give it to another role.

## 4. Ship

**Send the PR to the reviewer** with the link to the accepted plan. Do not read the diff. Its agent wrote none of the PR. It
posts `Verdict: FAIL at <sha>. Round <k> of 3.` before each fix, then a PASS that names its own commits, or
`Stopped by reviewer`. It checks the code against the issue and
[the accepted plan](../reviewer/SKILL.md#against-the-accepted-plan), with the
[security and outbound-data check](../reviewer/SKILL.md#security-and-outbound-data). **A departure from the plan is a
finding**, and so is data going out that no accepted issue asks for.

**Trust it: do not review again.** Only when the reviewer was your own agent, run its evidence command once on that head.
Read and obey the project's [business rules](../principles/references/business-rules.md), then merge in dependency order:

```bash
@PLUGIN@-work merge <pr> --repo <owner>/<repo> --dry-run     # every gate, nothing changed
@PLUGIN@-work merge <pr> --repo <owner>/<repo>
```

It merges only when every gate allows it: a PASS on the PR's current head by somebody who did not write it, its security
section in order (`can-merge`), the [merge rules](../github/references/pull-requests.md#merge-rules), the required
checks, not behind `main`, no conflict, no `risk:money-path`. It rebases exactly that head, deletes the remote branch, and
confirms that the PR is `MERGED` and its issues are `CLOSED`.

**A `REFUSED` line means do not merge**, and never go around it: no merge by hand, no `--admin`. A red check or a branch
behind `main` goes back to the reviewer, whose new head needs a new PASS. `risk:money-path`: ask a person to merge. A
project that keeps the merge for a person, or asks for more approvals, wins.

**Then** post the [merge comment](assets/example/merge.md), tell the reviewer `MERGED` so that it removes its worktree, and
send the next wave. When every child is merged, run the card's `Done when` on `main`, post a `close` comment and close the
card. The owner gets one [report](assets/example/report.md): what merged, what stopped or is blocked, and which commits
only the reviewer saw.

**`Stopped by reviewer`** ends that package. The PR stays open, the branch stays on GitHub, the issue stays open and
blocked, and so does the card. Report it to the owner; do not merge, overrule or restart it, or ask for a fourth round.
What depends on it is not sent; the rest goes on.
