---
name: deslop
description: "Clean up a diff before commit or review: debug output, dead code, comments that repeat the code, bare lint suppressions, checks for impossible states, wordy PR text. Also for 'tighten' or 'unslop'."
metadata:
  group: process
  summary: "Clean a diff before review: debug output, dead code, noisy comments"
---

# Deslop

Clean the files the caller names, else the diff against `main` with the working tree. **Change only what the diff added
or touched.**

## 1. Let the linter report first

Run the project's formatter and linter. The templates' settings report debug output (`fmt.Println`, `print`, `dbg!`,
`console.log`), bare `//nolint`, `# noqa`, `# type: ignore` and `@ts-ignore`, unused code, and commented-out Python. Fix
each at its place; do not suppress it. A project without these rules: look for them yourself.

## 2. Look for what no linter reports

- **A check for a state that cannot happen:** `if x == nil` or `if x is None` after the boundary validated it, `?.` on a
  value the type says is there, `.unwrap_or_default()` that hides a bug. Remove it. A check **at** a boundary stays.
- **A suppression without a reason:** `#[allow(...)]`, `eslint-disable`. Fix the cause, or write the
  reason beside it.
- **Commented-out code, unused exports, props and parameters.**
- **A TODO without an issue link.**
- **A comment that repeats the code,** a phase marker (`// Step 1`), "added for X" (git has it). Keep only a *why* the
  code cannot show: a constraint, an incident's link, a unit. A constraint ("do not reorder: the offset commit follows
  the database commit") is better as a test or a type: offer that, and keep the comment until it exists.

## 3. Prove

Run the formatter, linter and tests of each touched language again (`make verify`). A cleanup that changes behaviour is
none: undo it.

## Pull request and commit text

Short plain sentences: what changed, why, how it was verified. No filler ("This PR aims to", "robust", "seamless",
"leverage"), no emoji, no claim without evidence.

**Reply:** what you removed, counted per kind; each constraint you offer as a test; the last lines of the verify run.
