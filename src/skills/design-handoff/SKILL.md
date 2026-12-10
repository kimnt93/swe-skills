---
name: design-handoff
description: "Hand a design over as a pull request developers can build from: the design PR (the brief, every screen and state, what changed in this version, the data contract and its gaps, porting notes); Playwright screenshots of every state at desktop, tablet and mobile widths in CI; a check that fails the handoff on a missing state or screenshot, a colour outside the tokens, an accessibility-lint error, an axe violation, sideways overflow, a real network call or a screen that cannot port; an agent-browser pass over every state with diffs against the last version; porting notes for Next.js or Vite, Tauri and React Native. The designer never calls a real API and never merges. Use when a design is ready for the owner or the developers, to check a design PR, or to build the real UI from an accepted design."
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
- **Proven on the head it shows.** `make verify` exits 0 on the committed head before the PR opens and before each new
  version is shown; CI uploads that head's screenshots.
- **Rounds are commits.** Each version is new commits on the same PR, never a force-push, so every version the owner
  saw stays reachable by its SHA.

## The checks

| Check | Where it runs | Fails on |
|---|---|---|
| `scripts/design_check.py` | `make verify`, so CI and every agent | a missing state, width or screenshot; a stale or wrong-sized screenshot; overflow; an axe violation; a console error; a colour outside the tokens; an accessibility-lint error or a rule that is not an error; a screen that cannot port; a network call; the screenshot image and Playwright at different versions |
| `scripts/browse_states.py` | the designer, before each version, on the running design | an axe violation, a console or page error, a layout shift; it reports what changed since the last version |
| unit tests and flows | `make verify` | a state the gallery lacks, a broken transition, a flow that does not reach its state |

Each rule, its output and how to fix it: [checks](references/checks.md).

## The pull request

What the PR holds and says, the screenshots, the versions, the data contract and its gaps: [pull request](references/pr.md).

## Building it

Which parts move unchanged and what each platform rewrites, for Next.js or Vite, Tauri and React Native:
[porting notes](references/porting.md). A phone app is built with [mobile-code](../mobile-code/SKILL.md). The developers build from the merged design at its commit; they never change it.
A design change the build needs goes back to the designer as a new round.

## Done

The design PR is open on the design repository, `make verify` exits 0 on its head, CI holds the `design-shots`
artifact of that head, the PR body follows [pull request](references/pr.md), and the last browse pass reported no
problem.
