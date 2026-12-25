---
name: playbook-plan
description: "Only a plan is wanted before anyone builds: a new feature, a change across files or a hard bug becomes a card, an architect's plan on it and a decision; then it stops. To plan and build, use playbook-build."
metadata:
  group: start
  summary: "Plan only: CTO card, architect analysis comment, back to the CTO to accept, then stop"
---

# Playbook: Plan

A problem goes in; an **accepted plan on the issue** comes out. Then **stop**. This playbook writes no code, creates no
implementation branch, opens no PR and merges nothing.

**Asking** follows [the asking rule](../principles/references/never-block-on-the-human.md); this playbook still stops at
the accepted plan.

Read `ORCA skills get orchestration` before the first message; [who gets what](references/orchestration.md) lists every
message, and [bot-orchestration](../bot-orchestration/SKILL.md) says who may send which: when an architect bot exists,
delegate to it. A full run, from the problem to the acceptance: [example](references/example.md).

All comments may appear under one repository account, so each issue and comment ends with `Created: <agent name>`.

`<work-package skill>` (any `<name skill>`) is the folder `work-package` beside this one, or `<prefix>-work-package` in an
install whose folders carry a prefix. `@PLUGIN@-work` not found? Run `python3 <github skill>/scripts/work.py` with the same
words.

## 1. CTO/CEO: turn the problem into a card

Use the `write-issue` skill on the repository that owns the problem: a `planning` card (`<AREA>-<NN>`) for one outcome,
or an `epic` (`<AREA>-00`) for an initiative with children. It states the problem and the outcome, not the design.
Create it, read back what was stored, and keep its number.

An existing issue is used if it passes `package_lint.py issue --kind planning` (or `epic`); otherwise fix its fields
before sending it.

## 2. CTO/CEO: send it to the architect

Pick the architect: the architect bot when one exists, otherwise your own agent. An architect bot gets a
[handoff](assets/example/architect-brief.md); your own agent gets an [agent brief](assets/example/agent-brief.md). Either
carries the issue URL, what to answer, the limits, and **the return address** (who gets the result, and which chat). Then
**end your turn**; the result comes to you.

## 3. Architect: analyse and comment on the issue

An architect **bot** gives the analysis to its own planning agent, checks the plan and answers for it; the comment is
signed with the bot's name.

Use the `write-comment` skill: [analyse the code first](../write-comment/references/plan.md#analyse-the-code-first),
then post **one** comment on the issue, signed `Created: <your agent name>`. You write no plan file and open no
implementation issues.

| Card | Comment kind | Template |
|---|---|---|
| planning card | `plan` | [plan.template.md](../write-comment/assets/plan.template.md) |
| epic | `epic-plan` | [epic-plan.template.md](../write-comment/assets/epic-plan.template.md) |

On an epic, the table names the child issues the CTO/CEO has created; a child that does not exist yet is listed by ID.

```bash
AGENT_NAME="<agent name>" python3 <work-package skill>/scripts/package_lint.py comment --kind plan --body-file plan.md
gh issue comment <n> --repo <owner>/<repo> --body-file plan.md      # prints the comment URL
```

The plan is complete when a developer could start every package without asking a design question: its choices are
[decided or open](../write-comment/references/plan.md#decided-or-open).

## 4. Architect: send it back to the CTO/CEO

**Posting the comment is not the end of your job.** An architect **bot** sends the
[return report](assets/example/return-report.md) to the return address in the handoff; an **agent** reports only to the
bot that started it, which checks the comment first. The report gives the verdict line (`PLAN READY` or `PLAN BLOCKED`),
the comment URL, the recommendation, and what is open for the owner, if anything. Then end your turn.

If the card is not ready after you looked in the code, docs, issues and past decisions (no observable outcome, missing
access, a contradiction), comment what is missing and send back `PLAN BLOCKED` with everything needed, in one batch.
Never guess a requirement, and never stay silent.

## 5. CTO/CEO: confirm, then stop

Read the **comment on the issue**, not only the report. Check it against the card: the `Goal` is met, every scope line
is covered or explicitly dropped, the rejected approach is a real one, every choice is decided with its reason or open
as the asking rule allows, and each gate is a command. Risky logic has its `Logic rules`, each with a source and cases with
numbers ([logic-proof](../logic-proof/references/rules.md)): accepting the plan freezes them. Post **one** `decision` comment
([format](../write-comment/references/other-comments.md#decision-ctoceo)):

- **`Accepted by CTO (<name>).`** the plan version, your answer to each open question the asking rule lets you answer,
  and what happens to the packages (build now or backlog). Never answer for the owner: take their questions to them in
  one batch. Accept before the reply only when the design does not depend on it; the acceptance names each question and
  the packages or steps that wait, and none of those starts until the owner answers.
- **`Changes required by CTO (<name>):`** concrete changes only. Send them to the same architect; it posts a new comment
  (`Plan v2`), leaves the old one, and sends it back. Repeat from step 4.

**Stop here.** Report the issue URL, the accepted comment and the decisions. The issue stays open. Do not create child
cards, start a developer or open a worktree for the build. Building is a separate request, and it starts at stage 3 of
its pipeline with this accepted plan: `playbook-build`, which builds the packages, has the reviewer check them against
this plan and merges them.

Inside `playbook-build` these steps are its stage 2: there the acceptance says the packages are built now, and the run
goes on to stage 3 instead of stopping.

## State: read it from the issue

| On the issue | The next step |
|---|---|
| a card, no plan comment | send it (step 2), or the architect is still working |
| a plan comment, no CTO comment | the CTO/CEO confirms (step 5) |
| `Changes required by` as the latest decision | the architect revises (steps 3 and 4) |
| `Accepted by` for the latest plan version | done: nothing left in this playbook |

## Never

- Plan only in a chat or a local file: the issue is the record.
- Let the architect end without sending back, or accept its own plan.
- Continue into implementation after the acceptance.
- Paste issue or comment text into a shell command, or a secret into an issue, comment or message.
