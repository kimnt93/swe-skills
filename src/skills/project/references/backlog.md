# Backlog

- **One issue per unit of work.** Its branch is named as the [github](../../github/references/branches-and-commits.md)
  skill says; the PR says `Closes #N`.
- **Labels** come only from the [catalog](../../write-issue/references/catalog.md). The manager sets them when it creates
  the issue (the `write-issue` skill).
- **Milestones** group issues for a release or a goal; a goal from the human becomes a milestone with
  its issues.
- **Triage** (daily, or when a request comes in): dedupe against open issues (`gh issue list --search
  "<words>"`), ask for the missing acceptance criteria only if the code, docs, issues, past decisions and an experiment
  cannot settle them ([the asking rule](../../principles/references/never-block-on-the-human.md)), then create the issue.
- **Blocked:** label `blocked` and a comment with the reason.
- **Done:** the PR merged closes the issue; the manager checks the acceptance against the merged
  `main` before closing the parent issue.
