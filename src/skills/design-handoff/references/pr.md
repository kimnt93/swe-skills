# The design pull request

One design request, one design PR, on the design repository, linked to its card. It uses the one PR template of the
`work-package` skill, so the same linters pass it; the design fills its sections as below. A filled example:
[design PR](../../playbook-design/assets/example/pr.md).

- **Branch and title** as every package: `<id>/<slug>` from `main`, `feat(<id>): <what it designs>`.
- **Opened** when the linter, the unit tests and the browse pass are clean, ready for review and never as a draft. CI runs
  `make verify` on it; the owner sees the version when that is green.
- **Each version** is new commits on the branch: never amend or force-push what the owner has seen.

## What each section says

| Section | For a design |
|---|---|
| `Closes #<card>` | the design card on the design repository |
| `## Why` | the brief: who, the task they finish, what success is |
| `## What changed` | the version and its head; every screen with its states; what changed since the last version, point by point; the data contract and its gaps; the porting notes of this design |
| `## Scope` | what the design covers and leaves out; that no product code is built in it |
| `## Blast radius` | the design repository only: no product code, no API call, nothing deployed |
| `## Verification` | the unit tests, the flows and the screenshots with their counts, `make verify`, the browse pass, and where the screenshots are |

## Versions

Begin `## What changed` with the version the owner is looking at:

```text
Version 2 at 0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d: the screenshots are the design-shots artifact of its CI run.
```

Update that line and the change list with every version; the owner accepts a version by its SHA, and the reviewer and
the merge use exactly that SHA.

## The data contract and its gaps

Name the contract file and, per gap, what the design needs that the API does not send (or the API does not exist
yet), so the build card can carry it:

```text
- Contract: `src/contract/orders.ts`; the live stream sends `order.created` and `order.updated` with a `seq`.
- Gap: the order list API has no `item_count`; the design shows it on every row.
```

## Porting notes

Only what this design adds to the general [porting notes](porting.md): a primitive with no direct native counterpart,
a gesture, a layout that changes between widths, a live behaviour the platform must keep.
