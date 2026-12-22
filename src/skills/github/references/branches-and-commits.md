# Branches and commits

## Branch

**The name is a rule, not a habit.** An issue whose title starts with its ID (`API-03: ...`) gets `<id>/<slug>`
(`api-03/cancel-order`, the `work-package` skill). Every other issue gets `<type>/<issue>-<slug>`: a type from the list
below, the **number of a real issue**, then a lowercase slug of letters, digits and hyphens. `pr_lint.py` reports any
other name. Never invent a number, never use a run id or a date in its place.

**No issue yet? Create one first, then branch.** Check `gh issue list --search "<words>"` for a duplicate; if none,
create it with the `write-issue` skill and use the number it prints.
Work that is not your card's issue (a bug you found, a missing doc, a follow-up) becomes its own new issue, not a
silent extra change on this branch.


```bash
git fetch origin
git switch -c <type>/<issue>-<slug> origin/main      # feat/42-cancel-order, fix/57-dup-events
```

Types: `feat` `fix` `refactor` `perf` `test` `docs` `chore` `ci` `build`. One branch per issue; an issue's
Orca worktree gets a branch named the same way (`--branch feat/42-cancel-order`).

## Commit

```bash
git add <the files of this unit>        # never `git add -A` blindly: check `git status` first
python3 <github skill>/scripts/agent_identity.py git --author "<agent name>" -- \
    commit -m "feat(orders): add CancelOrder use case" -m "Rejects orders that are already filled."
```

- **Conventional Commit subject:** `<type>(<scope>): <subject>`: imperative, at most 72 characters,
  no period. Scope = the area (`orders`, `api`, `web`, `ml`). `!` after the scope marks a breaking change.
- **One logical unit per commit,** green on its own (`make verify` or at least the unit's tests).
- A body only when the why isn't obvious; never restate the subject.
- No generated files, build output, `.env`, keys.

## Push

```bash
python3 <github skill>/scripts/agent_identity.py check --author "<agent name>"    # 0 problem(s)
git push -u origin HEAD
```

**Check after push:** `git status -sb` shows `## <branch>...origin/<branch>` with nothing ahead.

## Keep up with main

```bash
git fetch origin
python3 <github skill>/scripts/agent_identity.py git --author "<agent name>" -- rebase origin/main   # your own branch only
git push --force-with-lease                    # only on a branch only you push to
```

Never rebase or force-push a branch another agent or person pushed to, unless it was handed over to you: ask its owner.
Resolve conflicts by keeping both intents, only in the files the issue owns (the [integrator](../../integrator/SKILL.md)
skill), and continue under your name too, or the human becomes the committer:

```bash
GIT_EDITOR=true python3 <github skill>/scripts/agent_identity.py git --author "<agent name>" -- rebase --continue
```

Re-run `make verify` after.
