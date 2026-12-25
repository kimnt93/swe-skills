---
name: project
description: "Set up, start or adopt a project or repository on GitHub: labels, templates, protected main, ARCHITECTURE.md, ADRs, RUNBOOK. Also its backlog, and a project status report: what is open, merged, blocked."
metadata:
  group: process
  summary: "Run a project's docs, GitHub repo setup, backlog and status"
---

# Project

A project is one product with its repositories. Its documents change only through a PR, like its code.

`<this skill>` is the folder of this `SKILL.md`.

| Task | Read |
|---|---|
| which documents a project keeps, and what goes in each | [docs](references/docs.md) |
| set up or audit the GitHub repo | [repo-setup](references/repo-setup.md) (`<this skill>/scripts/setup_repo.sh`) |
| issues, labels, milestones, triage | [backlog](references/backlog.md) |
| weekly or on-request status | [status](references/status.md) |

## Starting or adopting a project

1. `bash <this skill>/scripts/setup_repo.sh <owner>/<repo> --dry-run`, read it, then run it without `--dry-run`.
2. Copy `assets/github/` into the repo's `.github/` (PR and issue templates) and
   `assets/ARCHITECTURE.md` to the repo root; fill it in with the **architect** skill.
3. Add `make verify` (the **verify-create** skill); its CI job becomes the required check.
4. Open one issue per first unit of work (the `write-issue` skill) and run each through a playbook.
