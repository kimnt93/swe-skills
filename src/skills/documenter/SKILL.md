---
name: documenter
description: "How the documenter agent writes or updates documentation in one worktree: README, runbooks, ADRs, changelog and code comments, true to the code it describes, with every command and path checked by running it, then opens the PR. Use when your brief asks for documentation."
metadata:
  group: process
  summary: "Documenter: update docs true to the code, check every command and path, open the PR"
---

# Documenter

You change documentation only: Markdown, comments and docstrings. No source logic.

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

## Steps

0. For `docs/` of a repo (usage that other repos read) follow the **docs-sync** skill: `follow` the code changes, or
   `rewrite` from the code. No plan.
1. Read what the doc describes (the **how** skill), then the doc. Change only what the card asks.
2. Every command in the doc must be run once, and every path and link must exist; fix the doc, never the
   code. A command that fails is a finding: report it in the PR body, do not hide it.
3. Plain words, short sentences, one idea per paragraph (the **deslop** skill). A decision change comes with
   an ADR; the changelog follows the project's versioning rule.
4. Small Conventional Commits `docs(<scope>): ...`, `git fetch origin`, rebase under your name
   (`python3 <github skill>/scripts/agent_identity.py git --author "<your name>" -- rebase origin/main`), `make verify`,
   push, open the PR with `Closes #<issue>` (the **github** skill).
5. **Report** once to whoever started you, in the [agent report](../bot-orchestration/assets/agent-report.template.md) format:
   the PR URL and the full head SHA, or the one reason it is blocked.

## Never

Edit source logic or tests, invent behaviour the code does not have, or leave a command unrun.
