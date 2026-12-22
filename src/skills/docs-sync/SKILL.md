---
name: docs-sync
description: "Write, correct or update documentation: docs/, a README, a runbook, an ADR or doc comments, after a change or because it is stale or missing. Every command and path in it is tried. For the change log use changelog."
metadata:
  group: process
  summary: "Docs: bring docs/, README, runbook or ADR in line with the code, every command and path tried"
---

# Docs

A change is finished when `docs/` describes it. Another repository that depends on this one reads `docs/README.md` first
and opens a reference file only for the section it needs, so `docs/` is the public usage. Where each kind of content goes:
[layout](references/layout.md).

| You | Do |
|---|---|
| build an issue that changes documented behaviour | update `docs/` from your own diff, in the same PR |
| are started to sync the docs of somebody's change | the same from their diff, committed in their worktree; no push and no PR: they open it with your commit in it |
| have a docs-only issue | the changes since the docs were last touched (`git log -1 --format=%H -- docs`), or `docs/` again from the code when it is stale or missing, in a PR of its own ([developer](../developer/SKILL.md)) |

1. **Compare.** `git diff <base>...HEAD` against `docs/README.md` and `ls -R docs/`. In a rewrite, read the entry points, the
   public API, the commands and the config keys instead. For another document, read what it describes first.
2. **Each changed public behaviour** (an endpoint, a command, a flag, a config key, an event or table other repositories
   use, an exit code, an error) has one section: correct it, or add it to its topic's file, `docs/references/<topic>.md`. An
   internal change (a refactor, a test, a private function) writes nothing. Delete what the code no longer has.
3. **Keep the index true:** one line per reference file in `docs/README.md`, with what it covers and when to open it.
4. **Run every command and open every path and link you wrote.** One that fails is a finding: fix the doc when the doc is
   wrong, report it when the code is. Never change code or tests to fit a doc, and never describe what the code does not do.
5. Plain words, short sentences, one idea per paragraph (`deslop`). Commit as `docs(<scope>): ...`, one topic per commit.

A decision that changes gets an ADR, a change users see gets its `CHANGELOG.md` line (`changelog`). A README, a runbook, an
ADR and doc comments follow the same steps 2, 4 and 5: change only what was asked.

An agent reports once to whoever started it, in the
[agent report](../bot-orchestration/assets/agent-report.template.md) format: the head and the docs it changed, or "no docs
change".
