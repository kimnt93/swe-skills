# Changelog

What is new in the current version, one line per change that a user notices. Older versions are not kept here: git has
them. `make publish` refuses a version without an entry.

## 1.1.0

**Changes you have to act on**

- Everything runs in **Orca**: bots hold the roles and start the agents. The older workflow engine, the `play-*` skills
  and the other ways to start an agent are gone.
- Harness, model and reasoning effort come only from your team's **agent table**. There is no default: fill it with
  `swe-cli agents init` before an agent starts.
- The plugin is always called `swe`: `PLUGIN_NAME` is no setting any more. Installed under another name, run
  `python3 dist/<old name>/scripts/install.py uninstall --detected` in the source folder, then `make install` and `make cli`,
  delete `~/.local/bin/<old name>-cli`, and rename `~/.config/<old name>` to `~/.config/swe`.
- `formal-verify` is replaced by `logic-proof`. Run `swe-logic-gate setup` once more where `swe-logic-gate setup --check` says that something is old.
- **57 skills instead of 68.** Eleven are part of a neighbour now. Where your own instructions name one, name the other:

  | Gone | Its job is in |
  |---|---|
  | `planner`, `intake` | `write-issue` |
  | `integrator`, `ci-fixer` | `developer` |
  | `documenter` | `docs-sync` |
  | `manager` | `swe`, the entry point |
  | `verifier`, `verify-maintain` | `verify-create` |
  | `why` | `how` |
  | `reflect` | `correct` |
  | `orca-cli` | Orca's own guide: `ORCA skills get orca-cli` |

- A service that sets only `DEPLOYMENT_ENVIRONMENT` must set `ENV_NAME`. Its logs now honour `RUN_ENV`.
- `install.sh` is gone: an agent installs, updates and removes the skills from [INSTALL.md](INSTALL.md).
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
  `swe-logic-gate run --full --there` makes the same report on another computer.
- **Testing as a user:** `web-testing`, `api-cli-testing` and `mobile-testing` give pass or fail per function with
  screenshots, videos and bugs ready to file, all in one report.
- **Mobile apps:** `mobile-code` with a tested Expo template, and `mobile-build` for an Android emulator here and an iOS
  simulator on a Mac over SSH.
- **Design by writing it:** `ui-design`, `mock-data` and `design-handoff`: a running app on mock data, every state at
  three widths.
- **`swe-work start`, `submit`, `merge` and `delegate`:** one command per job. It prints each gate, and writes nothing
  after a refusal. A solo merge is checked by it too (`merge <pr> --self --head <sha>`).
- **`swe-build-slot`** limits how many heavy builds run at once on a shared machine. With `--no-slot` it takes heavy tests
  too, and where the user's systemd has a `jobs.slice` with a `MemoryMax`, all of them share that limit: when memory runs
  out a job ends, not the program that runs the agents. The `sccache` server of all builds keeps the user's store, whatever
  `HOME` or `SCCACHE_DIR` a job has; name another one in `~/.config/sccache/config`. It never ends by itself: stop it once
  after a change of that file or an update of `sccache`.
- **`disk-cleanup`:** frees the disk of a build computer: old build output and test runs, unused Docker things and package caches. It
  reports first, leaves everything that it does not know, and runs every night without an agent.
- **`swe-build-slot --there`** runs a build or a test on another computer of the team: it copies the worktree, runs the
  command within the places and the memory limit over there, and gives back its output, its exit code and the reports that
  you name. Which computers these are stands in a list of your own, which `config.json` names (`"computers"`). Without a
  list, or when none has a place, the command runs here. Nobody has a login over there: what a `Cargo.lock` names in private
  repositories comes from your cargo cache, when the computer takes these repositories. The copy there belongs to the
  repository: one worktree after the other has it, so a compile cache knows the path. Of what another worktree left there, only
  the crates stay that Cargo had loaded.
- **`swe-cli computers`** registers the computers that build for each other. For a new one, one login that you made by hand is
  enough: `add` shows each step on each computer, waits for the yes of the owner, and opens the ways from every computer that
  sends builds to every one that takes them, each with a key of its own and to a user without rights. `check` tries every way,
  `apply` does what is missing, `remove` takes a computer out.
- Agents decide what can be undone and ask only about the rest. Your own business rules, such as a blocked merge window,
  stand in your project's `AGENTS.md`.

**Changed since the first builds of 1.1.0**

Finding and reading a skill:

- A description begins with the words of a request and is at most 220 characters, so that a harness which cuts it still
  shows when to open the skill. `api-cli-testing` and `delegate` keep their longer one: measured, agents find them more
  often with it.
- The skills say each rule once, and leave out what their template, a linter or a tool's own guide says. `principles` is one
  page with three house rules of their own, and 17 general pages of the entry skill are gone.
- Every skill names its scripts so that an agent finds them from the project it works in. `mock-data` and `ui-design` are
  listed beside `design-handoff`, no longer under Languages.
- A command in a skill says which folder `<name skill>` is.
- An update also renews the copy of the plugin that Claude Code made when it was installed and never reads again: agents look there
  for the skills and found old ones. One line says so. `swe-cli update` also works where only projects have the plugin.
- `developer` and the templates for a brief say where the skills lie, and that nobody searches the whole disk for a file.
- The folder of every skill in the repository has a short `README.md` for people: what you get, when to use it and how to ask
  for it. It is not installed, so it costs an agent nothing.

Working with issues and pull requests:

- The playbooks use `swe-work start`, `submit`, `merge` and `delegate`.
- The full check of a repository (`make verify`, all its tests) runs once, in the CI of its pull request. Before a push an
  agent runs the tests of what it changed and what CI does not run; its bot and the reviewer read the green run instead of
  running it again. A repository without CI gets its full check on the agent's machine, once.
- The agent table takes rows of your own, and a fault in one row stops only that row. Where it has the optional row
  `coding`, every agent that changes files runs on it: a brief on a difficulty is refused with the lines to write.
- One lint checks a pull request in every script, its issue's owned files included (`pr_lint.py --issue <n>`). Both
  branch forms are accepted, and an error is one line with the right call.
- A developer resolves merge conflicts in the files that its issue owns.
- The reviewer lists a finding it could not prove as "not proven" instead of dropping it.
- A bot can delegate to a bot on another computer.
- A bot can start its agent on another computer: `swe-work delegate --on <computer>`, on the same row of the agent table
  and with the same checks.
- A chat that one bot opens at another is named after the job, then the sender, in at most 25 letters
  (`Staging disk space · CEO`), so you recognize it in the list on a phone.
- Every rebase in the skills keeps the agent's name as committer.
- `pr_loop.py can-remove` lets go of a clean worktree whose commits are on `main`, though its branch was never pushed.
- The role skills no longer ask for report lines, plan files or a project change log that nothing reads, and the playbooks
  name only Orca commands and guides that exist.

Builds on a shared machine:

- For a build or a test run of more than a minute, `swe-build-slot --there` is the first choice now and the queue on this
  computer the second. `build-slot` has a passage about it that a bot copies into every brief, and the brief templates have it, too.
  An older brief without that line stays valid. It also sends the full logic check there and names `--memory`.
- `swe-build-slot --there` takes along the checkouts beside a worktree that its manifests name by path (`Cargo.toml`,
  `pyproject.toml`, `package.json`, `go.mod`, `go.work`), and those that they name. `--with` is only for what no manifest names.
- `swe-logic-gate` does the same, here and with `--there`: a project that needs `../library` is checked where it is, without a
  copy made by hand. The report names each such repository with its commit, and says when it has uncommitted changes.
- `swe-build-slot` runs up to two more builds while this computer has room: when both slots are busy, the first in the queue starts after
  ten seconds, and at least 30 seconds after the last such start. `--status` says whether there is room, and why not. Linux only,
  and not where a list of computers names the places of this one. A call with `SWE_BUILD_SLOT_MAX=2` waits for the first two slots,
  and one behind it that may take one more passes it.
- For that room `swe-build-slot` looks at how long the jobs themselves waited for the disk, no longer the whole computer: one search
  through all files kept the two more slots closed, while the builds hardly waited. Without a `jobs.slice` the whole computer counts as
  before. `--status` shows both shares of the last minute and whose they are.
- `swe-logic-gate run --there` runs here when a program that the manifest starts, such as `go`, is missing on the other computer and not
  here, and one line names it. Before, every test "did not run" there, which read like broken rules.
- `swe-logic-gate run --there` comes back here at once when a test did not run there, as one that needs a browser or a database which it finds
  through a variable: before any planted fault, and one line says which test and why. Before, it planted all faults and ended with "not judged".
- `swe-build-slot --there` leaves a computer alone whose work waited for a processor half of the last minute or more, while a slot is
  free here: the command runs here, and one line says why. The full logic check with `--there` does the same. `--on` goes there.
  What the builds there waited counts, not the other work of that computer, unless that goes before them. `--there --status` shows both.
- `swe-build-slot` in front of `swe-logic-gate` holds no slot for the whole check any more, since the gate takes one for each of its
  builds. `swe-build-slot --there` in front of its `run` is refused, with the right call.
- A call of `swe-build-slot` that has waited for ten seconds says once when another computer of the list has a free place.
- `swe-build-slot --memory 3G` gives one run a limit of its own inside the one that all jobs share, also with `--no-slot` and
  `--there`, and says which of the two ended it. A `systemd-run --user --scope` as the command now stays in the shared limit, and
  no longer fails with the newest systemd (`was already loaded`); with `--there` it is refused, with the right call.
- On another computer old copies make room before their week is over when its disk gets full, so it does not stop taking builds.
- A job on another computer survives three minutes without a sign from here, no longer only 30 seconds: a busy line or a busy
  computer ended builds.
- When a computer closes a connection at once, as its `sshd` does for a while after some failed logins, `swe-cli computers` tries
  again also when `ssh` says nothing about it, and `swe-build-slot --there` says so.
- `swe-build-slot` hands on the arguments of a command as they are. In the slice, a newer systemd put its own values for
  `${x}` and `$$` into them, so a shell script given as an argument did something else.
- An `sccache` server that is just stopping no longer counts as running, so the next build starts one. A server that a
  service of yours runs is used.
- Where the list of computers names the places of a computer, its own builds and those that others send count together.
- `swe-build-slot --status`, and the last line of `--there`, show the memory that the jobs need themselves. Before, the files
  that the kernel keeps in memory while there is room counted too, so every long build seemed to need its whole limit. Before the
  first job of a slice they show 0, no longer the memory of the whole computer.
- `swe-build-slot` says when the current folder or `CARGO_TARGET_DIR` lies in memory, as `/tmp` does on many systems: what is
  built there counts against the limit of all builds until somebody deletes it. It only says so.
- Test runs that were ended no longer fill a `/tmp` in memory for three days: before a job starts in the slice, `swe-build-slot` removes
  the `.lock` that such a run of `pytest` left, an hour after its last change, and the next runs of `pytest` delete the folder.
- A test that passed leaves no files in a `/tmp` in memory: `swe-build-slot` tells `pytest` (7.3 and later) to delete its `tmp_path`, in a
  job under the shared memory limit, here and with `--there`. `PYTEST_ADDOPTS='-o tmp_path_retention_policy=all'` keeps all files.
- `swe-build-slot --status` says how much of the memory in use is files, such as those in a `/tmp` that lies in memory.
- `logic-proof`: `setup` takes TLC from an address whose file never changes, so it works on a new computer again. Who has another file
  than the pinned one reads in `setup --check` and in `run --full` what to do.
- When a program outside `jobs.slice` fills the computer, the kernel ends that program first, and no longer every job before it. A job
  still goes before the small programs of a session. Without a slice a job goes first, as before.
- The gate of `logic-proof` is a command, **`swe-logic-gate`** (Linux and macOS), so no agent has to search for `logic_gate.py`. Issues
  and pull requests that name that file stay valid.
- `swe-logic-gate run` looks at the memory that all jobs share before it starts one more check: it fills no `jobs.slice` any more in which
  others build. One check always runs, a wait does not count for its time limit, and a long one is said. With room, or without a
  slice, as many run at once as before.
- A check of `swe-logic-gate run` that is ended because the memory of all jobs was full, or that fails while another job is ended for it,
  runs once more, alone, so the whole check need not. When it happens again, it is "not proved", as before.
- A planted fault costs `swe-logic-gate run --full` one small test run, once it was noticed on that computer: only the suites that hold the
  test, first the test that noticed the fault the last time, only the files that hold it, and for `pytest` a stop at the first failure and one
  process when the test has few cases. The report is the same.
- A planted fault ends as soon as it is noticed, also the first time: once each rule that has to notice it has a failed test, the other test
  runs of this fault end with all that they started, and those that wait do not start. The report is the same.
- A `swe-logic-gate run --full` that passed does not run again for the same files: for 24 hours, on the computer where it was called, the next
  one prints the same section at once, also for the reviewer in another worktree. The line `Run` says when it ran. That is the own check of
  whoever reviews or accepts the work: `--again` is only for doubt about that run itself, and `run --help` says what each option is for.
  How many jobs a build has, where it goes, how the output looks and what `uv run` sets make no other run.
- `swe-logic-gate run` starts a further suite or build beside its own only while the computer has a processor to spare, by the rule that
  `swe-build-slot` has for one more build (Linux). So several gates at once no longer fill it. One always runs, a wait does not
  count for a time limit, and a long one is said. With `--there` the builds on that computer count.
- A `timeout` of the logic check does not count what other work takes from the check (Linux, also with `--there`). Before, a suite on a busy
  computer ran into its limit, and its rules were "not proved". One that hangs ends at its limit as before, and an endless one after four
  times its limit on the clock at the latest. When a check that was held back reaches its limit, a line says how long that took.
- `swe-logic-gate run` always runs the code of the file as it lies there. Python could take what it had kept of a planted fault for the right
  code, or the other way round, when both had the same length and second: rules of right code were "Broken", or a fault counted as noticed
  or not noticed when it was not so. Run `run --full` once more where a report surprised you.
- The same for other tools: go shows no old result for a changed file that only a program started by a test reads, and cargo builds in the
  copy also when your settings name one folder for all builds. A gate whose terminal is closed takes its planted fault out and
  ends its checks, and on Linux the next run ends what a killed gate left running.
- A `swe-logic-gate run` that is stopped starts no other check any more. Those that waited for a turn or for memory began then.

Services, data and frontends:

- The frontend templates use Vite 8.3.8 and Next.js 16.4.5.
- The templates with a Rust core for Python use pyo3 0.29, numpy 0.29, pyo3-polars 0.28 and polars 0.55.2. The GORM,
  SQLAlchemy and Expo templates pass their checks at today's versions.
- Python error reporting stays below version 3 of `sentry-sdk` and reads a DSN that is mounted as a file. The logging
  library is pinned to a commit, and `pycodestyle` is gone.
- The Rust templates strip their test programs: a large one shrinks to about a quarter. `rust-code` says how a crate with
  many test files gets one test program instead of one per file.
- The Dagster template has a `make validate` that works.
- Vite, Dagster and Pathway images run also when they were built on a machine with a strict umask.
- The security scan finds a rate limiter that a change removes.
- The method skills (`how`, `interrogate` and the like) do the work themselves and start agents only when you ask for it.

Testing, mobile and design:

- `web-testing` runs a plan with its own runner, one command for the whole plan. The browser by hand is for looking at an
  app first, for going through a failure, and for a step the plan has no action for.
- `ui-design` decides a look before the first screen: what the design has to match, typeface, palette and density with a
  reason each, and the one thing people recognise it by.
- The time of a click taken by hand is right on every system; on some it was off by up to a second.
- `mobile-build` finds the build queue also where the skill folders carry a prefix, and says how a simulator app is
  signed. `mobile_test.py --self-test` passes on a machine without `ffmpeg` and says what it did not check.
- The design and Expo templates are free of two npm warnings of severity high (`vite`, `parse5`).

Installing:

- A build that fails leaves the installed skills in place, and removing the skills keeps a skill of your own.
- `swe-cli update` refreshes only the harnesses that have the plugin and stops at the first step that fails.
  `swe-cli changelog` reads the project you are in.
- Installing, updating and `status` see the Codex plugin also when another plugin's marketplace is gone, and say what to
  repair and when a harness lists every skill twice. `swe-cli update --dry-run` ends with exit 1 when a step would fail.
- The documentation says each thing once: `docs/skills.md` lists every skill in a line, and the pages that retold the
  skills are gone. The plugin's home page is this repository.
