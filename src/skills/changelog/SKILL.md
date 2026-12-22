---
name: changelog
description: "Add or check the CHANGELOG.md entry of a pull request, cut a release, or answer what changed or shipped in a repository since a date. For why the code changed use how."
metadata:
  group: process
  summary: "Change logs: a CHANGELOG.md entry in every PR that changes behaviour, and the release steps"
  version: "1.0"
---

# Change log

Every repository keeps a `CHANGELOG.md` with a `## [Unreleased]` section ([format](references/format.md)). It tells users
and operators what changed for them.

**The author of a PR** adds one line there, in the same PR, under `Added`, `Changed`, `Fixed`, `Removed` or `Security`:

- What a user or operator can now do or must now do, in the present tense, with the PR's link:
  ``- Cancel an open order with `DELETE /v1/orders/{id}` ([#41](https://github.com/acme/api/pull/41))``. One line per change: no
  dump of commit messages, no ticket jargon, no secret and no private link.
- A breaking change starts with `**Breaking:**` and says what to do; a migration or a config change names the step.
- Every change of behaviour, an API, a schema, a message format, a config key or a dependency version users see needs a
  line. `docs`, `chore`, `ci`, `test`, `style` and `build` PRs need none.

**The reviewer** checks that the line is there and true. A missing or wrong one is a finding:
its builder adds it on the same branch, and the new head is checked again.

**A release** of one repository: rename `## [Unreleased]` to `## [x.y.z] - YYYY-MM-DD`, add a fresh empty one, through a PR, then tag and release
(`gh release create`). Breaking: major; `Added`: minor; only `Fixed`: patch. Never rewrite a released section: correct
it with a new line.

**"What changed?"** Read the change log and what merged since:
`gh pr list -R <owner>/<repo> --state merged --search 'merged:>=2026-11-01'`.
