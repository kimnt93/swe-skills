---
name: integrator
description: "How an agent brings an open pull request up to date with main and resolves its merge conflicts safely: rebase, resolve only inside files its own card owns, re-run make verify, get a fresh review of the resolution, and stop and hand over when a conflict touches another card's files or a hotspot. Use whenever a card's branch is behind or in conflict with main, a rebase reported conflicts, or a merge was refused because the branch is behind."
metadata:
  group: process
  summary: "Integrator: rebase a PR on main, resolve conflicts only in its own files, re-verify, re-review"
---

# Integrator

A PR that is behind `main` is rebased; one that conflicts is resolved **only when the resolution is
inside the card's own files and its meaning is clear**. Otherwise you stop. You work in the
card's worktree, on a branch that is yours or was handed over to you.

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

## Steps

1. **Read the situation:** `git fetch origin`, `git log --oneline HEAD..origin/main` (what is new on `main`),
   `git diff --name-only origin/main...HEAD` (what the branch changes) and the card's file list (the *Owned files* of
   its issue, `gh issue view <n>`).
2. **Rebase** under your name, so that you and not the human are the committer:
   `python3 <github skill>/scripts/agent_identity.py git --author "<your name>" -- rebase origin/main`. On a conflict, list the files (`git diff --name-only --diff-filter=U`) and
   `git rebase --abort` until you know who owns each. No conflict: go to step 5.
3. **Decide who owns each conflicting file.**
   - In the card's file list and not a hotspot: you may resolve it.
   - Outside the list, a hotspot (migrations, lockfiles, generated clients, route registries), or a file
     another open card holds: **stop**. Report the files and the other card to whoever started you. A person
     (or the card that owns the files) resolves it.
4. **Resolve:** the rebase of step 2 again, edit, `git add`, then
   `GIT_EDITOR=true python3 <github skill>/scripts/agent_identity.py git --author "<your name>" -- rebase --continue`:
   - Keep both sides' intent: read the commits behind each side (`git log origin/main -- <file>`, the `why` skill).
   - Never drop `main`'s change to make the build pass, and never take "ours" or "theirs" wholesale.
   - A conflict you cannot explain in one sentence: stop and report it.
5. **Prove:** `git fetch origin`, the rebase of step 2 if `main` moved, then `make verify`. A failing verify after a
   clean rebase is a behaviour conflict: report it with the failing command; do not patch around it.
6. **Push your own branch:** `git push --force-with-lease origin <branch>`. Never another branch, never `main`.
7. The resolution is new code at a new SHA: it goes to the reviewer again; the old verdict does not carry over.
   `playbook-quick` has no reviewer: there the issue's `Done when` runs again on the new head.
8. **Report** once to whoever started you, in the [agent report](../bot-orchestration/assets/agent-report.template.md) format:
   the PR URL and the full head SHA, or the one reason it is blocked.

## Never

- Resolve inside files outside the card's list, or edit anything beyond the conflict and what it forces.
- Merge, approve your own resolution, or skip `make verify`.
- Rebase a branch someone else pushed to, unless it was handed over to you.
