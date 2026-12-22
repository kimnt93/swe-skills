# Example: from a problem to an accepted plan

A complete run for one problem: "users cannot export the orders they filtered". The project, files and names are made
up; the shape is what to copy. Every message: [who gets what](orchestration.md).

| # | Who | What | File |
|---|---|---|---|
| 1 | CTO/CEO | writes the planning card and creates the issue | [card](../assets/example/card.md) |
| 2 | CTO/CEO | sends the brief to the architect, ends the turn | [brief](../assets/example/architect-brief.md) |
| 3 | Architect | analyses and posts one plan comment on the issue | [plan comment](../assets/example/plan-comment.md) |
| 4 | Architect | sends the result back to the CTO/CEO | [return report](../assets/example/return-report.md) |
| 5 | CTO/CEO | reads the comment, checks its decisions, accepts, **stops** | [acceptance](../assets/example/acceptance.md) |

## The issue afterwards

```text
Issue #42  EXPORT-00: Export the filtered order list as CSV          labels: enhancement, backend, medium, orders
  body       planning card (CTO)
  comment 1  Architecture & Planning      Created: Architect (example)
  comment 2  Accepted by CTO              Created: CTO (example)
  state      open; no branch, no PR
```

## A parent issue (epic)

The same steps with the [epic](../../write-issue/assets/example/epic.md) and the
[epic plan](../../write-comment/assets/example/epic-plan.md): `--kind epic`, then `comment --kind epic-plan`.
