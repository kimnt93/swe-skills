# Branches and commits

## Branch

`<id>/<slug>` (`api-03/cancel-order`) for a package issue, whose title starts with its ID (`API-03: ...`; the
`work-package` skill). `<type>/<issue>-<slug>` (`feat/42-cancel-order`) for every other: the number of a real issue, never
an invented one, a run id or a date. `@PLUGIN@-work start <issue>` checks that work may start and makes the branch from the
newest `main` under that name.

No issue yet: create one first, with the `write-issue` skill. A bug, a missing doc or a follow-up you find on the way
becomes its own issue, not a silent extra change here.

Types: `feat` `fix` `refactor` `perf` `test` `docs` `chore` `ci` `build`. One branch per issue.

## Commit

```bash
git add <the files of this unit>        # never `git add -A` blindly: check `git status` first
python3 <github skill>/scripts/agent_identity.py git --author "<agent name>" -- \
    commit -m "feat(orders): add CancelOrder use case" -m "Rejects orders that are already filled."
```

- **Conventional Commit subject:** `<type>(<scope>): <subject>`: imperative, at most 72 characters,
  no period. Scope = the package's ID (`api-03`) or else the area (`orders`, `api`, `web`, `ml`). `!` after the scope marks
  a breaking change.
- **One logical unit per commit,** green on its own (the unit's tests).
- A body only when the why isn't obvious; never restate the subject.
- No generated files, build output, `.env`, keys.

## Push

`@PLUGIN@-work submit` pushes, after its checks. A push without a pull request:

```bash
python3 <github skill>/scripts/agent_identity.py check --author "<agent name>"    # 0 problem(s)
git push -u origin HEAD
git status -sb                                 # nothing ahead of origin/<branch>
```

## Keep up with main

```bash
git fetch origin
python3 <github skill>/scripts/agent_identity.py git --author "<agent name>" -- rebase origin/main
GIT_EDITOR=true python3 <github skill>/scripts/agent_identity.py git --author "<agent name>" -- rebase --continue   # after a conflict
git push --force-with-lease                    # submit does it for you
```

A plain `git rebase`, or a plain `--continue`, makes the human the committer. Afterwards run the tests of what you changed
again; the push starts the full check in CI.

Never rebase or force-push a branch another agent or person pushed to, unless it was handed over to you (the reviewer's
[fix loop](../../reviewer/references/fix-loop.md#behind-main)): ask its owner. Which conflicts you may resolve:
[developer](../../developer/SKILL.md#keep-it-mergeable).
