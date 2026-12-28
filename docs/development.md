# Development

For whoever changes this repository, an agent as a rule. The rules are in [AGENTS.md](../AGENTS.md): read them first.

## Build settings

The plugin is always called **`swe`**: `/swe`, `/swe:go-code`, `swe-cli`. No setting changes that. In `src/` the name still
stands as a placeholder, which the build fills.

Build settings live in `plugin.env`. Put private values (your real domain, owner) in a git-ignored `plugin.local.env`, for example
`PLUGIN_DOMAIN ?= mycompany.io`. An environment variable always wins.

## Enforced, not just written

| Rule | Enforcer |
|---|---|
| Go data structs: no pointers, no `omitempty` | `go-code/scripts/structcheck` (Go tests; run by `make verify`) |
| Python: no pydantic, no pandas | ruff `TID251` in the py-code template |
| goose migrations: `CONCURRENTLY`, defaults, destructive markers | `db-migrations/scripts/check_migrations.py` |
| API contract: `/v1`, `/docs`, `/healthz`, port 3000 | `api-contract/scripts/audit_api.py`, `probe_api.py` |
| money-path: replay, duplicates, redelivery | `replay-test/scripts/replay.py` |
| rules of risky logic: a proof that is none, a model without a link to the code, a rule about nothing, a fault nobody notices, a rule changed quietly, saved answers that are out of date | `logic-proof/scripts/logic_gate.py --self-test`, its examples run by `tests/logic_proof_test.sh`; it reports and blocks nothing |
| every skill has a short README in one form, true to its folder, and the build leaves it out | `scripts/check_readmes.py`; `tests/checks_test.py`, `tests/build_test.sh` |
| TypeScript: strict, no `any`, no `console` | the `ts-code` templates' `tsconfig.json` and ESLint config |
| architecture: layers and imports | Go `archcheck`, Python `lint-imports` (both in `make verify`) |
| one place sets harness, model and effort; an agent that changes files runs on the row `coding` where the table has it | `agent_table.py` (no default), `delegate.py`, the "one agent table" checks in `tests/enforcement_test.sh` |
| Orca is the only way agents start; no model id in a tracked file | `tests/enforcement_test.sh` |
| a good submit: branch, title, body, issue, size, scope | `github/scripts/pr_lint.py` |
| one command per job (`swe-work start`, `submit`, `merge`, `delegate`): every gate runs, nothing is written after a refusal | `github/scripts/work.py`; `tests/work_command_test.py` |
| installing touches only what it wrote, and says so when it failed; the copy that Claude Code keeps equals the build after an update, and the harness's own files stay | `scripts/install.py`; `tests/install_test.py` |
| repo: rebase only, protected `main`, labels | `project/scripts/setup_repo.sh` |
| "done" means proven | `verify-create/assets/verify.mk` + the `verify` CI job in `deployment-setup` |
| security and outbound data on every reviewed PR: the verdict's `## Security` section, no unasked outbound path | `work-package/scripts/package_lint.py`, `github/scripts/pr_loop.py`, `issue_gate.py asked`; their self-tests and `tests/enforcement_test.sh` |
| the security scan: sends nothing, prints no secret, never reads a broken diff as clean | `security-review/scripts/security_scan.py --self-test`; the fixture diffs in `tests/fixtures/security-diffs` |
| a test run: allowed targets, production approvals, secrets and evidence outside repositories | `web-testing/scripts/testkit.py`, `web_test.py`, `api-cli-testing/scripts/io_test.py`; their self-tests and `tests/testing_skills_test.sh` |
| a mobile run: one virtual device per run by serial or UDID, claimed; stop and delete only what it made; only git's files go to the Mac, one folder per worktree under one parent; the Mac is never named in a file | `mobile-build/scripts/android.py`, `ios.py`, `mobile_common.py`, `mobile-testing/scripts/mobile_test.py`; their self-tests (fake `adb`, `ssh`, `xcrun`, `agent-device`) and `tests/enforcement_test.sh` |
| heavy builds share one FIFO queue of build slots: order, MAX, up to two more while there is room, past those that may not take one, an older copy in the same queue, job limits, dead waiters, nested calls, a whole logic check that holds none, cancel (SIGTERM, SIGHUP, SIGKILL, process group), the installed command | `build-slot/scripts/@PLUGIN@-build-slot.py`, `scripts/install.py`; `tests/build_slot_test.py` (Linux, macOS and Windows in `.github/workflows/build-slot.yml`) |
| all jobs share one memory limit: in the slice a command keeps its pid, signals, exit code, folder, environment and slot; one that takes too much ends alone and says so; one with `--memory` ends by its own limit, also in a script and with a `systemd-run`; without a slice nothing changes | the same script, and `logic_gate.py` for its checks; `SliceTest` and `NoSliceTest` in `tests/build_slot_test.py`, in a small slice of their own |
| a build on another computer: what goes there and never goes, also for Cargo, the neighbours that a manifest names, what stays there for the next worktree, its places, limits, exit codes, cancel, a lost line, a full one while a slot is free here, no second hop, a list with mistakes; old copies make room, once and never under a command; who waits here hears of a free place there | the same script; `tests/build_there_test.py`, with a stand-in for `ssh` |
| the logic check on another computer: the same report as here, nothing of another worktree, as many checks at once as the job has room for, its end | `logic_gate.py --self-test`, each kind of report made here and there; `tests/logic_there_test.py`, with the real build-slot command |
| a program that the manifest starts and that is missing there and not here: the check runs here and names it, before any check ran there | `logic_gate.py --self-test` (`goes_there`); `tests/logic_there_test.py` |
| a test that did not run there: the check comes back here before any planted fault, waits for no other suite, ends what runs there and says the reason of the suite; one that fails or is late there does not bring it back | `logic_gate.py --self-test` (`comes_back`); `tests/logic_there_test.py` |
| a planted fault costs few and small test runs, and its report is the same: the suites that hold the test, the test that noticed it before, the command of one test, the way back when that gives no answer | `logic_gate.py --self-test` (`plants_cheaply`, `remembers`, `runs_small`) |
| the other tests of a planted fault end once it is noticed, with all that they started, here and on another computer; those that another rule needs go on, and the next fault builds and runs properly | `logic_gate.py --self-test` (`ends_when_noticed`, `ends_all_of_it`); `tests/logic_there_test.py`; with real builds: `tests/logic_proof_test.sh` |
| the code that a logic check runs is that of the file as it lies there: with a planted fault, after it, between two in one file and in the next run, also after a gate that was killed; no clock decides it, and nothing outside the copy is deleted | `logic_gate.py --self-test` (`runs_what_lies_there`, for which the clock stands still, and `builds_in_the_copy`) |
| a full logic check that passed does not run again for the same files; another file, another word, a setting that can change whether a test passes, a run that failed, was stopped or was late, and a quick one do; `run --help` says when `--again` is right | `logic_gate.py --self-test` (`passes_once`, `same_run`, `helps`); its line `Run` in a pull request: `package_lint.py --self-test` |
| a logic check starts a further suite or build only while there is room for the processor, here and on another computer; the short runs of the TLA+ checkers go on, one always runs, no wait counts for a time limit | `logic_gate.py --self-test` (`spares_the_processor`); `tests/build_slot_test.py`; `tests/logic_there_test.py` |
| the time limit of a check does not count what other work takes from it, here and on another computer; one that sleeps or hangs ends at its limit, one that never ends after four times that on the clock | `logic_gate.py --self-test` (`counts_fairly`, beside busy programs on one processor); `tests/logic_there_test.py` |
| the logic check of a project that needs other repositories: they lie beside it in the copy and are only read, the report names their commits, no planted fault in one | `logic_gate.py --self-test`; the same report on another computer: `tests/logic_there_test.py` |
| the computers that build for each other: nothing before a yes, one list for all, ways from who sends to who takes and no other, one key for each computer that sends and only from its address, a build user without rights, the rest after a break | `build-slot/scripts/computers.py`; `tests/computers_test.py`, with stand-ins for `ssh`, `sudo`, `useradd` and the others |
| the disk clean-up deletes only what has the mark of a build or a download, is old and is used by nobody; what cannot be checked stays | `disk-cleanup/scripts/clean.py`; `tests/disk_clean_test.py` with a stand-in for Docker, and on GitHub's machines with the real one |

## Make targets

| Target | What it does |
|---|---|
| `make build` | render `dist/swe/` from `src/` |
| `make validate` | build, then validate (names, links, groups, portability, placeholders) |
| `make <harness>` | build, validate, install into that harness only: `make claude`, `make codex omp hermes ...`; the options are at the top of the `Makefile` |
| `make install` | the same for every harness detected on this machine |
| `make harness` (`make list`) | list every supported harness (55), detected ones marked |
| `make skills` | list the skills |
| `make <harness> REMOVE=1` | uninstall (only what this tool installed) |
| `make cli` | link the `swe-cli` command into `~/.local/bin` |
| `make test` | build, enforcement, harness, frontend, testing-skill, logic-proof, build-slot (here, on another computer, the register of computers), installer, disk clean-up and cli tests |
| `make docs` | write `docs/skills.md` and the `.github` copies of the issue and PR templates |
| `make package` | `dist/swe-<version>.zip` |
| `make publish` | release `dist/swe/` into a publish repo, commit and tag (`PUSH=1` pushes) |

`tests/logic_proof_test.sh` runs the `logic-proof` examples end to end when Lean, everystate and TLC are in the cache
of the installed skill (`~/.cache/swe-logic`), and says SKIP with the command that puts them there when they are not. Without them it
still runs `tests/logic_proof_examples.py`: each example as an ordinary project, under the linters of its language's template;
`LOGIC_TOOLS_REQUIRED=1` makes missing tools a failure.

**Another version of a TLA+ checker.** The gate pins everystate and TLC by SHA-256 (`EVERYSTATE`, `EVERYSTATE_FILES`, `TLC`, `JARS` in
`logic_gate.py`). everystate answers alone in every quick run, so compare it with TLC before you change its pin. The script plants random
mistakes in our own models, runs both and prints where they differ:

```bash
python3 tests/tla_checkers.py --checker <the new program> --count 300   # about 10 minutes, 2 at a time (--jobs)
python3 tests/tla_checkers.py --checker <the new program> --only mistakes --seed <n>   # the mistakes of an earlier run again
```

`DIFFERENT` (exit 1): do not take that version. `LOOSER`: TLC refuses the model as malformed and everystate answers; the full run then says
"not proved", so it stops nothing, but a new form belongs in `references/tla.md`. The lines before say which of the three rare forms in
`tests/fixtures/tla-rare/` the new version gets right: when it is all of them, shorten the warning in `tla.md`. Take the digests of
everystate from its release page and compare them with the files you downloaded, and change the version in `SKILL.md`, `tla.md`, `manifest.md` and
`other-tools.md`. The tests with the real tools run a short comparison with a fixed seed.

**TLC comes from Open VSX, not from its release.** The file of the release v1.8.0 on GitHub is another one after each commit there, so its
pin was dead within days. 1.7.4, the last release whose file stays, knows no `POSTCONDITION`, `TLCExt` and `TLCGet("stats")`, and every
recorded run needs them. The TLA+ project's own editor extension carries TLC and the CommunityModules, and Open VSX keeps each version of
it and refuses to publish one twice. To take another TLC, choose a version from `https://open-vsx.org/api/tlaplus/vscode-ide/versions?size=100`,
put its address and SHA-256 (the same address, ending in `.sha256`) into `TLC_PACKAGE`, and those of the two jars in its folder
`extension/tools` into `JARS`. `X-Git-Revision` in `META-INF/MANIFEST.MF` of `tla2tools.jar` is the commit it was built from. Then with
`LOGIC_TOOLS=<a new folder>` these pass: `logic_gate.py setup`, `tests/tla_checkers.py --count 300` and
`LOGIC_TOOLS_REQUIRED=1 tests/logic_proof_test.sh`. The commit `52a6ba2d82` corrects the division that `tla.md` warns of: with a TLC that has it, take that
warning out. Who has the old file keeps it, and `setup --check` and `run --full` tell them to run `setup`.

`make test` runs `tests/testing_skills_test.sh` without a browser: the API and command-line runner against the local
fixture in `tests/fixtures/web-app/`. Run the browser half after changing a testing skill. It needs `uv`, `ffmpeg` and
once `uv run --with playwright==1.65.0 playwright install chromium`; `--keep <empty directory>` keeps the evidence:

```bash
bash tests/testing_skills_test.sh --browser --keep ~/test-evidence/fixture-run
```

**Why the phone tests use agent-device.** One small tool drives Android and iOS headless, every plan step is one command and
every failure has a code. Maestro was tried on an emulator: a second plan language with one verdict per flow and no time per step,
a 350 MB archive on a JVM, and analytics libraries that one variable has to switch off.

## What runs on GitHub, and what only here

| Workflow | When | What |
|---|---|---|
| `checks.yml` | every pull request, and `main` | `make validate`, also with another domain, and the light suites of `make test`, one job each; about 2 minutes |
| `build-slot.yml` | a change to the build queue, the logic gate or the installer | `tests/build_slot_test.py` on Linux, macOS and Windows, and `tests/build_there_test.py` and `tests/logic_there_test.py` on Linux |
| `templates.yml` | every Monday, a pull request that changes a skill's `assets/`, and by hand (`gh workflow run templates.yml`) | `tests/template_check.py`: a job per shipped template, at the newest versions its own ranges allow, with its linters, tests and an audit. When one fails it opens one issue, or adds to the open one; a pull request only prints it |

A suite that you add to `make test` runs in `checks.yml` by itself. `python3 tests/template_check.py --list` names the
templates, and `logic-tools`, which is `logic_gate.py setup` into an empty folder; run one with
`swe-build-slot python3 tests/template_check.py <name>`. GitHub stops scheduled runs after 60 days
without activity in the repository: [switch the weekly run on again](runbooks.md#4-switch-the-weekly-template-check-on-again).

These run only on a machine of yours, so run them before a pull request that touches what they test:

- `bash tests/frontend_test.sh`, with `--docker` for the images;
- `bash tests/logic_proof_test.sh`, with `LOGIC_TOOLS_REQUIRED=1` for the real Lean, everystate and TLC;
- `bash tests/testing_skills_test.sh --browser`;
- `python3 tests/build_there_test.py --list <file> -j 1` after a change of `--there`: every case against two entries of your own
  [list](../src/skills/build-slot/references/another-computer.md#the-list), two users of one computer. It starts small commands
  there, in a folder of its own that it deletes.

**A skill that goes away:** add its name to `RETIRED` in `scripts/validate_skills.py`, and no page can send an agent there
again. A name that is also an ordinary word goes into the check of removed skills in `tests/enforcement_test.sh` instead.

## Layout

```
plugin.env           build settings (owner, version, domain, description)
src/skills/          the skills; src/skills/router/ becomes /swe
src/agents/          Claude Code subagents (worker, adversary); they name no model
src/manifests/       plugin manifests with placeholders
scripts/             build.py, install.py, validate_skills.py, gen_docs.py, publish.sh
cli/                 the `swe-cli` command (bin/main) and its tests
docs/                for maintainers and operators; skills.md is generated
tests/               build, enforcement, harness and frontend tests, fixtures
config.example.json  the shipped config.json: it only names where the team's agent table is
INSTALL.md           what an agent follows to install, update or remove the skills
CHANGELOG.md         what is new in the current version, one line per change (make publish requires its entry)
dist/                build output (git-ignored); never edit it
```
