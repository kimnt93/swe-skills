# Changelog

What is new in the current version, one line per change that a user notices. Older versions are not kept here: git has
them. `make publish` refuses a version without an entry.

## 1.1.0

**Changes you have to act on**

- Everything runs in **Orca**: bots hold the roles and start the agents. The older workflow engine, the `play-*` skills
  and the other ways to start an agent are gone.
- Harness, model and reasoning effort come only from your team's **agent table**. There is no default: fill it with
  `swe-cli agents init` before an agent starts.
- `formal-verify` is replaced by `logic-proof`.
- A developer delivers the whole issue in one pull request, with unit **and** functional tests. A tester works only when
  a request asks for testing.
- A `PASS` without a `## Security` section, with a proven finding, or with an outbound path that its issue does not ask
  for is refused.

**New**

- **Ten playbooks**, from a request to its end: `build` (the default), `plan`, `refactor-plan`, `design`, `review`,
  `ship`, `test`, `security`, and `quick` and `solo`, which run only when a request names them.
- **Merge rules:** work is built and merged only for an approved issue. An issue from an account with write access is
  approved as it is; anyone else's waits for the owner's comment `Accepted by owner.`
- **One style** for issues, comments, branches, commits and pull requests: templates that you can edit, linters that
  follow them, and the agent's own name on everything it writes.
- **`security-review`:** a check of every reviewed pull request for risks and for data that leaves, with a scanner that
  lists what to look at first.
- **`logic-proof`:** the rules of risky logic in plain words, checked on the real code. It reports and blocks no merge.
- **Testing as a user:** `web-testing`, `api-cli-testing` and `mobile-testing` give pass or fail per function with
  screenshots, videos and bugs ready to file, all in one report.
- **Mobile apps:** `mobile-code` with a tested Expo template, and `mobile-build` for an Android emulator here and an iOS
  simulator on a Mac over SSH.
- **Design by writing it:** `ui-design`, `mock-data` and `design-handoff`: a running app on mock data, every state at
  three widths.
- **`swe-work start`, `submit`, `merge` and `delegate`:** one command per job. It prints each gate, and writes nothing
  after a refusal. A solo merge is checked by it too (`merge <pr> --self --head <sha>`).
- **`swe-build-slot`** limits how many heavy builds run at once on a shared machine.
- Agents decide what can be undone and ask only about the rest. Your own business rules, such as a blocked merge window,
  stand in your project's `AGENTS.md`.

**Changed since the first builds of 1.1.0**

- `web-testing` runs a plan with its own runner, one command for the whole plan. The browser by hand is for looking at an
  app first, for going through a failure, and for a step the plan has no action for.
- The time of a click taken by hand is right on every system; on some it was off by up to a second.
- A developer resolves merge conflicts in the files that its issue owns.
- The role skills no longer ask for report lines, plan files or a project change log that nothing reads.
- `orca-cli` and the playbooks name only Orca commands and guides that exist.
- Every rebase in the skills keeps the agent's name as committer.
- The testing, mobile and design skills say which folder `<name skill>` in a command is.
- `mobile-build` finds the build queue also where the skill folders carry a prefix, and says how a simulator app is
  signed.
- `mobile_test.py --self-test` passes on a machine without `ffmpeg` and says what it did not check.
- One lint checks a pull request in every script, its issue's owned files included (`pr_lint.py --issue <n>`). Both
  branch forms are accepted, and an error is one line with the right call.
- `pr_loop.py can-remove` lets go of a clean worktree whose commits are on `main`, though its branch was never pushed.
- An agent installs, updates and removes the skills from one file, `INSTALL.md`; `install.sh` is gone. A build that fails
  leaves the old one in place, `swe-cli update` stops at the first step that fails, and removing the skills keeps a skill of
  your own.
- The documentation says each thing once:
  `docs/skills.md` lists every skill in a line; the pages that retold the skills are gone.
- The plugin's home page is this repository.
