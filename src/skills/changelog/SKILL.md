---
name: changelog
description: Keep change logs true across a project of one or several GitHub repos - every repo has a CHANGELOG.md with an Unreleased section and every pull request that changes behaviour adds its entry before merge. Use when opening, reviewing or fixing a PR that needs a change log entry, when cutting a release, or when asked what changed in a repo or in the project.
metadata:
  group: process
  summary: "Change logs: a CHANGELOG.md entry in every PR that changes behaviour, and the release steps"
  version: "1.0"
---

# Change logs

Each repo has one `CHANGELOG.md`. The PR's author writes the entry under `## [Unreleased]`, in the PR that makes the
change, **before merge**. It tells users and operators what changed in that repo.

## For the PR author

1. Add one line to `## [Unreleased]` in the repo's `CHANGELOG.md` **in the same PR**, under the right heading
   (`Added`, `Changed`, `Fixed`, `Removed`, `Security`). Create the file from [format](references/format.md) if the repo has none.
2. Write for the reader of the release notes, not the diff: what a user or operator can now do or must now do, in the present
   tense, one line, with the PR number: `- Cancel an open order with \`DELETE /v1/orders/{id}\` ([#41](https://github.com/acme/api/pull/41))`.
3. A breaking change starts with `**Breaking:**` and says what to do. A migration or config change names the step.
4. No entry is needed for: `docs`, `chore`, `ci`, `test`, `style`, `build` PRs. Anything that
   changes behaviour, an API, a schema, a message format, a config key or a dependency version users see **does**.
5. Push the change with the code; do not edit `CHANGELOG.md` in a separate PR.

## For the reviewer

Check the PR's diff contains the entry and that it is true: the line matches what the diff does, the heading fits, a breaking
change is marked. A missing or wrong entry is a finding (`gh pr diff <pr> -R <owner>/<repo> --name-only` shows whether the
file is touched). A PR that needs an entry and has none does not pass.

## For the manager

- **Before merge**: every ready PR has its changelog entry. A missing one goes back to whoever builds the PR (the
  developer bot or agent), who adds it on the PR's branch with this skill; checks run again and the new head is reviewed
  again under the playbook's rules.
- **Cutting a release** of one repo: rename `## [Unreleased]` to `## [x.y.z] - YYYY-MM-DD`, add a fresh empty `## [Unreleased]`,
  then tag and release with `gh release create`.
  The version follows the change kinds (breaking: major, `Added`: minor, only `Fixed`: patch).
- **Questions** ("what changed in api this month?"): answer from the `CHANGELOG.md` of each repo and the merged pull requests.

## Commands

```bash
gh pr diff <pr> -R <owner>/<repo> --name-only      # is CHANGELOG.md in the pull request
gh pr list -R <owner>/<repo> --state merged --search 'merged:>=2026-11-01'   # what merged since a date
```

## Rules

- **One line per change**, no commit-message dumps, no internal ticket jargon, no secrets or private URLs.
- **The entry ships with the code**: if the PR is reverted, the entry is reverted with it.
- **Never rewrite released sections**; fix a wrong released line with a new entry.

## Example prompts

- "the changelog entry is missing on api#41" -> manager: send it back to its builder
- "add the changelog entry for this PR" -> PR author steps
- "what did we ship across the repos this month?" -> read each repo's `CHANGELOG.md` and merged PRs, then summarise
