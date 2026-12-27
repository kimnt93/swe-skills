# Task Brief Templates

Use these templates when formulating self-contained briefs for delegated CLI agents.

A delegate that commits or writes on an issue or PR also needs `Your author name: <agent name>` in its brief: it commits
under that name and signs with `Created: <agent name>` (the `github` skill). One that names skills says how to open them:

```text
Skills: <the skills to work with>; open each by its name in your harness, or read `SKILL.md` in the folder of that name beside any skill you have; never search below `/` or the home folder
```

---


These are for a **one-off delegation** where you land the change yourself. An agent that a bot runs in a playbook gets
the [agent brief](../../bot-orchestration/assets/agent-brief.template.md) instead, and commits.

The `Row:` line is the row of the team's
[agent table](../../bot-orchestration/assets/agent-table.template.md) the worker runs on;
[which row](../../bot-orchestration/references/routing.md). These three are coding tasks: in a table that has the row
`coding`, write `Row: coding`. A task that changes no file keeps its rating and says `Deliver: report only`.

## 1. Feature Implementation

```markdown
# TASK BRIEF: Table View Pagination

Row: medium

## Objective
Implement client-side and server-side pagination for TableView component, including page size selector, jump-to-page input, and next/prev buttons.

## Target Scope Files
- Modify: `src/components/TableView.tsx`
- Modify: `src/components/TableView.test.tsx`
- Modify: `src/api/types.ts`

## Reference Files for Conventions
- `src/components/CardBase.tsx`
- `src/theme/tokens.ts`

## Guardrails & Boundaries
- **NO COMMITS**: Do NOT run git commit or git push. Leave changes uncommitted.
- Restrict modifications strictly to the files listed above.
- Preserve existing styling and TypeScript interfaces.
- Deliver the whole feature with its unit tests and functional tests, or say why one kind cannot apply.

## Verification Gate
Builds and tests: start every build or test run of more than a minute with `@PLUGIN@-build-slot --there <command>`; what is shorter, or needs the git history, a secret or a service of this computer, stays here: a compile with `@PLUGIN@-build-slot <command>`, heavy tests with `@PLUGIN@-build-slot --no-slot <command>`; a run that may take a lot of memory gets a limit of its own: `--memory 3G` before the command in any of these calls, no `systemd-run`; if the project has a `logic.json`: `@PLUGIN@-logic-gate run --full --there` takes the full logic check there by itself, and needs no git history there.

Run and ensure this command passes:
`npm test -- src/components/TableView.test.tsx`
```

---

## 2. Bug Fix

```markdown
# TASK BRIEF: Fix Concurrency Race in Cache Eviction

Row: hard

## Objective
Fix race condition where cache entries are read after invalidation has triggered but before eviction listener confirms removal.

## Target Scope Files
- Modify: `src/services/cache_manager.py`
- Modify: `tests/test_cache_manager.py`

## Boundaries & Constraints
- **NO COMMITS**: Keep changes uncommitted in working copy.
- Do not alter public method signatures of CacheManager.
- Add regression test reproducing the concurrent access pattern.

## Verification Gate
Builds and tests: start every build or test run of more than a minute with `@PLUGIN@-build-slot --there <command>`; what is shorter, or needs the git history, a secret or a service of this computer, stays here: a compile with `@PLUGIN@-build-slot <command>`, heavy tests with `@PLUGIN@-build-slot --no-slot <command>`; a run that may take a lot of memory gets a limit of its own: `--memory 3G` before the command in any of these calls, no `systemd-run`; if the project has a `logic.json`: `@PLUGIN@-logic-gate run --full --there` takes the full logic check there by itself, and needs no git history there.

`pytest tests/test_cache_manager.py`
```

---

## 3. Refactoring & Optimization

```markdown
# TASK BRIEF: Optimize Database Query Latency

Row: medium

## Objective
Refactor feed aggregation query from sequential N+1 ORM fetches into a single batch query with proper indices.

## Target Scope Files
- Modify: `src/repositories/feed_repository.py`
- Modify: `schemas/0042_add_feed_index.sql`

## Boundaries & Constraints
- **NO COMMITS**: Do not commit.
- Preserve the exact API output contract for get_feed_for_user.

## Verification Gate
Builds and tests: start every build or test run of more than a minute with `@PLUGIN@-build-slot --there <command>`; what is shorter, or needs the git history, a secret or a service of this computer, stays here: a compile with `@PLUGIN@-build-slot <command>`, heavy tests with `@PLUGIN@-build-slot --no-slot <command>`; a run that may take a lot of memory gets a limit of its own: `--memory 3G` before the command in any of these calls, no `systemd-run`; if the project has a `logic.json`: `@PLUGIN@-logic-gate run --full --there` takes the full logic check there by itself, and needs no git history there.

`pytest tests/test_feed_repository.py`
```
