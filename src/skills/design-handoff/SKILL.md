---
name: design-handoff
description: "Hand a finished design to the owner or developers, check a design PR, or build the real UI from an accepted design: what the PR holds, every state screenshotted in CI, porting to Next.js, Vite, Tauri and React Native."
metadata:
  group: process
  summary: "The design PR: every state at 3 widths in CI, a check that fails gaps, notes for porting it"
---

# Design handoff

A design is handed over when a developer can build every screen and state from it without asking the designer. This
is the pull request that carries it, the checks that hold it, and the notes for porting it.

## Rules that always apply

- **Mock data only.** The designer never calls a real API, never reads production data and never puts a credential in
  the design. The handoff check fails a network call, a remote URL and an environment read.
- **Never merge.** The design PR goes to the design repository; the designer never merges it, and never pushes to or
  merges in a product repository. The owner accepts a version, a reviewer judges that head and the CTO/CEO merges it
  ([playbook-design](../playbook-design/SKILL.md)).
- **Proven on the head it shows.** CI runs `make verify` [once](../build-slot/SKILL.md#steps) on every pushed head and uploads
  its screenshots. The owner is shown a version only when that run is green.
- **Rounds are commits.** Each version is new commits on the same PR, never a force-push, so every version the owner
  saw stays reachable by its SHA.

## The checks

`<this skill>` is the folder of this `SKILL.md`.

| Check | Where it runs | Fails on |
|---|---|---|
| `<this skill>/scripts/design_check.py` | `make verify`, in CI | a missing state, width or screenshot; a stale or wrong-sized screenshot; overflow; an axe violation; a console error; a colour outside the tokens; an accessibility-lint error or a rule that is not an error; a screen that cannot port; a network call; the screenshot image and Playwright at different versions |
| `<this skill>/scripts/browse_states.py` | the designer, before each version, on the running design | an axe violation, a console or page error, a layout shift; it reports what changed since the last version |
| unit tests and flows | `make verify` | a state the gallery lacks, a broken transition, a flow that does not reach its state |

Each rule, its output and how to fix it: [checks](references/checks.md).

## The pull request

What the PR holds and says, the screenshots, the versions, the data contract and its gaps: [pull request](references/pr.md).

## Building it

Which parts move unchanged and what each platform rewrites, for Next.js or Vite, Tauri and React Native:
[porting notes](references/porting.md). A phone app is built with [mobile-code](../mobile-code/SKILL.md). The developers build from the merged design at its commit; they never change it.
A design change the build needs goes back to the designer as a new round.

## Done

The design PR is open on the design repository, `make verify` is green in CI on its head, that run holds the
`design-shots` artifact, the PR body follows [pull request](references/pr.md), and the last browse pass reported no
problem.
