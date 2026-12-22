---
name: playbook-design
description: "The design pipeline: the CTO/CEO writes a design card on the design repository and sends it to the designer, who designs by writing it (React + TypeScript + CSS on mock data, every state of every screen at desktop, tablet and mobile widths) and opens the design PR with the screenshots in CI; the owner, or the CEO for them, iterates with the designer on that one design until they accept one version by its commit; a reviewer judges that head and the CTO/CEO merges it; then playbook-build builds the real UI from the merged design. The designer never calls a real API and never merges. Use when a request asks for a design, or for screens or a flow whose look is not settled yet, or names this playbook; to build a UI whose design is settled use playbook-build, the default."
metadata:
  group: start
  summary: "Design first: a design PR on mock data, iterated with the owner until accepted, then build"
---

# Playbook: Design

A request for a design goes in; an **accepted, merged design** comes out, and `playbook-build` builds the real UI from
it. The design is a running app on mock data in the design repository (the `ui-design`, `mock-data` and
`design-handoff` skills), never a picture and never product code.

```text
request ─► CTO/CEO: design card ─► designer: design PR, every state at every width ─► owner looks, answers on the card
                                        ▲                                                   │ changes
                                        └──────────── designer: next version, same PR ◄─────┤
                                                                                            │ accepts version <sha>
playbook-build ◄─ CTO/CEO merges ◄─ reviewer: PASS at <sha> ◄─ CTO/CEO records the acceptance ◄┘
```

**One design per request.** The designer makes one design and the owner iterates on it; no variants to pick from.
**The designer never calls a real API and never merges**: not its design PR, and nothing in a product repository.
**The look is the owner's call;** the reviewer judges only what a check can prove.

Messages and a run: [example](references/example.md). Who may message whom: [bot-orchestration](../bot-orchestration/SKILL.md).
**Asking** follows [the asking rule](../principles/references/never-block-on-the-human.md); this playbook's stops stay.

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

## Roles

| Role | Does | Does not |
|---|---|---|
| **CTO/CEO** | writes the card, sends it, passes each version to the owner and the answers back, records the acceptance, sends the accepted head to the reviewer, merges on its PASS, starts `playbook-build` | design, judge the look for the owner, review or change the design |
| **Designer** (the designer bot, else the CTO/CEO's agent on the card's row) | designs in its own worktree of the design repository, opens the design PR, pushes each version, reports each one | call a real API, use real data, make variants, merge, touch a product repository |
| **Owner** (or the CEO, when the owner leaves the call to them) | looks at each version, says what to change, accepts one version by its SHA | — |
| **Reviewer** | judges the accepted head: checks, security and outbound data, the head is the accepted one | judge the look, fix the design |

## 1. CTO/CEO: the design card

A package issue on the design repository ([write-issue](../write-issue/SKILL.md), lane `design`;
[example](assets/example/card.md)): who uses it and the task they finish, the screens it covers, the data and its API
(existing or still to build), the target platforms, what is out. Its `Done when` is `make verify` on the head and the
design PR open with every state at every width. One design repository per product: with none yet, ask the owner to
create it, and the first design PR fills it from the `ui-design` template.

Send it to the designer bot as a [handoff](assets/example/designer-brief.md), else to your own agent as an
[agent brief](assets/example/agent-brief.md). Design work is `medium`; a new design system or a flow of many screens is
`hard`. Then **end your turn**.

## 2. Designer: design, open the PR

In its own worktree of the design repository, on the card's branch, as the `ui-design` skill says: brief, flow,
design system first, contract and mock data, every state of every screen, every width, the browser check. Open the
design PR as [design-handoff](../design-handoff/SKILL.md) says ([example](assets/example/pr.md)) with `make verify`
green on its head, wait for the required checks, and report `PR READY` with the PR, the head SHA, the run with the
`design-shots` artifact and the browse result ([return report](assets/example/return-report.md)).

## 3. Rounds with the owner

The CTO/CEO sends the owner the PR, the version's SHA and its screenshots, and how to run the prototype
(`npm ci && npm run dev` on the branch). The owner answers on the design card, or in chat; the CTO/CEO posts a chat
answer on the card as a reply that quotes it, and sends the designer a follow-up that names the comment.

- **Feedback goes on the card,** never as a decision on the PR: a decision there counts review rounds.
- **The designer** restates each point as a change, pushes the next version to the same PR with `make verify` green,
  lists what changed per point and reports again. It may disagree once, with its reason; the owner decides.
- **Rounds have no limit,** but each has one design. A request for "a few options" gets one design and a note on what
  else was tried.

## 4. The acceptance

The owner accepts one version by its SHA. The CTO/CEO records it on the card as a decision
([example](assets/example/acceptance.md)) that names the version, the head and the owner's words. **The design is
frozen at that head:** any later commit voids the acceptance and is a new round.

## 5. Reviewer: judge the accepted head

Send the reviewer the PR and the accepted SHA. It reviews that head as any PR ([reviewer](../reviewer/SKILL.md)),
against the card and [design-handoff](../design-handoff/SKILL.md): the required checks green (the handoff check is in
`make verify`), the [security and outbound-data check](../reviewer/SKILL.md#security-and-outbound-data) (no network
path, no real data, no remote font, script or image), and the head equal to the accepted SHA. **It does not judge the
look and fixes nothing.** A FAIL goes back to the designer; the fix is a new version the owner accepts again.

## 6. CTO/CEO: merge, then build

**Before the merge**, read and obey the project's [business rules](../principles/references/business-rules.md). Then,
on the accepted head with the reviewer's PASS:

```bash
python3 <github skill>/scripts/pr_loop.py can-merge --pr <n> --repo <owner>/<repo>   # PASS on this head, not the writer's
python3 <github skill>/scripts/issue_gate.py pr <n> --repo <owner>/<repo>            # merge rules: allowed
gh pr checks <n> --repo <owner>/<repo> --required                                    # required checks green
gh pr view <n> --repo <owner>/<repo> --json headRefOid,mergeable,mergeStateStatus    # not behind, no conflict
gh pr merge <n> --repo <owner>/<repo> --rebase --match-head-commit <accepted sha> --delete-branch
```

`gh pr checks --required` printing `no checks reported` means the repository has **no** checks, not that one failed:
a design repository without its `verify` check is not ready, so stop and say so. A branch behind `main` goes back to the
designer: the rebased head is a new version. Confirm the merge, post the [merge comment](assets/example/merge.md) and
tell the designer `MERGED`; it removes its worktree.

Then start **`playbook-build`** for the real UI: its card names the design repository, the merged commit, the screens
and states, the data contract and its gaps, and the target platforms; the architect plans the port from the
[porting notes](../design-handoff/references/porting.md).

## State: what is there

| What you find | The next step |
|---|---|
| a card, no PR | step 2, or the designer is still working |
| a PR, no acceptance on the card | step 3 |
| an acceptance, and a commit after it on the PR | the acceptance is void: step 3 |
| an acceptance at the head, no verdict | step 5 |
| a PASS at the accepted head | step 6 |
| the design merged, no build card | step 6, `playbook-build` |

## One good, one bad

- **Good:** one design of the order screens, all 15 states at 3 widths; the owner asks for a calmer list and a
  bigger total; version 2 changes only those, the browse diff shows which states moved; the owner accepts version 2 by
  its SHA; the reviewer passes that head; the CTO merges it and sends the build card with the merged commit.
- **Bad:** three looks to choose from, wired to the staging API, with the screenshots taken on a laptop and one state
  missing at mobile width; after the acceptance the designer pushes "one small fix" and the merge takes it unseen.

## Never

- Call a real API, read production data or put real customer data into a design.
- Make variants for the owner to choose from.
- Merge as the designer, or push to a product repository.
- Merge a head the owner did not accept, or change the design after the acceptance without a new one.
- Build the real UI in this playbook: that is `playbook-build`.
