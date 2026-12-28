# The manifest and the gate

`logic.json` lists the rules and how each one is checked. One per project folder; the gate reads it from the current folder.
Paths in it are relative to it. `python3 $G check` says everything that is wrong with it. Complete examples:
`assets/example/logic.json` (Python, everything), `assets/properties/*/logic.json` (other languages).

## Start in your own project

1. Write the rules ([rules](rules.md)).
2. Move the logic into a pure function (calculation) or behind ports (worker), if it is not there yet.
3. Write the property tests in the project's normal test folder, from the asset of your language, with its helper file (`logic/every.py` and
   `logic/saved.py`, `internal/cases`, `tests/cases`): it holds the number of cases, the mark for a known broken rule and the saved answers.
   Rename the rule IDs.
4. A calculation: copy `assets/example/lean/` to `logic/lean/` and `assets/example/logic/payout_cases.py` to `logic/`, and write the
   adapter in the project's language (`payout_adapter` in the asset of your language). A worker: copy the `tla/` folder of the asset
   that is closest to `logic/tla/`.
5. Write `logic.json` in the folder where the test command runs. Take the asset's file and replace its rules; its `../../example/`
   paths become your `logic/` paths, and the generator runs from your own folder, so its command is only
   `["python3", "-m", "logic.payout_cases", "{count}", "{seed}"]`, without `dir`.
6. Add `.lake/`, `states/`, `.hypothesis/` and `**/testdata/rapid/` to `.gitignore`, those that apply. Commit `logic.json`, the models and
   `lake-manifest.json` if `lake` writes one.
7. `python3 $G check`, then `save` (it needs code and model to agree, and names the first case where they do not), then `run`, then plant
   one fault per rule, then `run --full --there`.

**These files belong to every card with risky logic, also when the card does not list them:** `logic.json`, `logic/`, the property test
library in the dependency and lock file (for tests only) and the lines in `.gitignore`. Name them under `Scope` in the PR body.

**Size.** Rules, models and tests often pass the limit of 400 changed lines. Do what the [submit rules](../../github/references/submit-rules.md)
say: the label `size:large`, and under `Scope` the count per part (product, tests, models, `logic.json`, saved files). Do not leave a
check out to stay below it. Keep `logic.json` short: one line per rule and one per fault, as in the examples.

The pull request linter of the [github](../../github/SKILL.md) skill knows neither these files nor the size: name both in the local run. On the
pull request the label lifts the size.

```bash
python3 <github skill>/scripts/pr_lint.py local --body pr.md --allow '<files of the card>' --allow logic.json --allow 'logic/**' \
  --allow 'tests/*_rules.py' --allow pyproject.toml --allow uv.lock --allow .gitignore --max-lines <count>
```

**A Python project with a `src/` folder and `uv.lock`** (the template of the `py-code` skill) needs four things:

- `uv add --dev hypothesis`, and `pythonpath = ["src", "."]` under `[tool.pytest.ini_options]`: the `"."` is for `logic/`, which pytest
  else finds only when `tests/` has an `__init__.py`;
- `"prepare": [{"command": ["uv", "sync", "--frozen"], "inputs": ["uv.lock", "pyproject.toml"]}]`;
- the tests as `uv run --frozen --with pytest-xdist==3.9.0 python -m pytest ...`, with the options of the example;
- the adapter as `uv run --frozen python -m logic.<name>_adapter`.

Do not copy the gate into the project: run the installed `@PLUGIN@-logic-gate`, so that a pull request cannot change its judge.

## Fields

A **command** is a list of words, `["go", "test", "./payout"]`, or `{"run": [...], "dir": "../other"}` for another folder. No shell:
no pipes, no variables. `timeout` is in seconds, and counts only the time in which other work on the computer did not hold the command
back (Linux), up to four times as long on the clock. A test command goes on after a failure: no `-x`, no `-failfast`, and `--no-fail-fast` for
cargo with several test files. Else the first broken rule hides the others.

| Field | What it says |
|---|---|
| `covered` | globs of the product files the rules are about (`*` one folder, `**` any depth). A diff that touches none needs no gate |
| `prepare` | commands to run once per copy, again only when an input changes: `{"command": ["npm", "ci", "--ignore-scripts"], "inputs": ["package-lock.json"]}` |
| `compile` | commands that fail when the code does not compile. Needed for planted faults in product code |
| `tests` | the property test suites: `command`; `results` (`pytest`, `cargo`, `go`, `tap`, or `{"pass": "...", "fail": "..."}`, two regular expressions with `{test}`); `files` (the test files, which are statement files); `only` (words to add to run a single test, with `{test}`: makes planted faults faster); `timeout` |
| `lean` | `dir`, `modules` (all that must be audited), `statements` (`Rule.lean` and `Spec.lean`), `timeout` |
| `cases` | shared cases: `name`; `generate` (prints cases; gets `{count}` and `{seed}`); `product` and `model` (one JSON object per line in, one per line out); `outcome` (the field to count, default `outcome`); `outcomes` (each one that must appear, with its least number); `count` (default 200000); `saved`: `file` and `test`, [see below](#saved-answers-and-runs); `timeout` |
| `tla` | per model: `name`, `dir`, `module` (the one with the promises), `statements`, `small` and `full` (configurations), `runs`, `timeout`, `full_timeout` |
| `tla[].runs` | `record` (writes `*.ndjson` into `{out}`), `module`, `config`, `damage`: at least one each of `drop`, `swap` (with the next event), `change` (needs `set`) and `double`; `run` is the file's name without `.ndjson`; `at` picks the first event with these values; `saved`: `dir` and `test`, [see below](#saved-answers-and-runs) |
| `rules` | see below |
| `faults` | `id`, `file`, `find` (exact text, exactly once in the file), `replace`, `noticed_by`: rule IDs, `cases:<name>`, `runs:<name>` or `lean`. Every one named must notice it |
| `assumptions` | `text`, `guard`: `{"test": "<name of a test in the suites>"}` or `{"alert": "<name>", "file": "<file that defines it>"}`, or `{"none": "<why, and who checks it>"}` when neither can exist: the report prints the reason once, and the run ends with exit 2 until somebody guards it. That is on purpose and stops nothing. No `guard` at all is a failed safeguard |

A rule: `id`, `rule`, `source`, `allowed`, `refused`, `tests` (its property tests), and where they apply:

- `package`: the package that builds it;
- `lean`: `statement`, `theorem`, `reached`, `cases` (the shared cases that tie the model to the code); without a proof yet
  `stuck` instead of `theorem` and `reached`;
- `tla`: `model`, `properties`, `off` (the constants to change so that the rule must break, `{"Fence": "FALSE"}`);
- `known_broken`: the link to the open issue, or the place where it is written down. The gate then expects a failing check, and says so
  when the rule starts to hold. Planted faults for the rule wait until then. How to mark the test: [rules](rules.md#a-bug-you-may-not-fix-now).

**`outcome` when the answer has no such field.** A function that returns only a number still has branches. Let both adapters add one
word for the branch that decided, such as `minimum`, `maximum` or `rate`, and count those: else a branch that no case reaches stays unseen.

## Saved answers and runs

Lean and the TLA+ checkers run only in the gate. So the gate leaves something for the project's own tests: `save` writes 500 shared cases with the
**model's** answers into `saved.file`, and each recorded run that the model accepted into `saved.dir`. The test named in `saved.test` compares
the real code with them in every `make verify`, in milliseconds, without Lean or Java. Property tests draw 100 to 1,000 small values
there; saved cases hold large ones too. Both files are written by `save` alone; never edit them. A line has at most 1,900
characters, unless one case or event alone is longer: the security scan of a pull request reads no line over 2,000. A longer run goes
on several lines, still one JSON array.

- `save` writes everything or nothing. Code and model differ, an outcome is missing or the model refuses a run: it names the first difference
  and ends with exit 1.
- Every `run` checks that the saved answers are still those of the model, and the saved runs still what the code does. They are not, or
  nothing was saved: a failed safeguard that says `run save`. `run --full` damages one of each, and the test must fail.
- The test's message: `<case>, expected <answer of the proved model>, got <answer>. A bug: fix the code. Changed on purpose: change the
  rule and the model, then run @PLUGIN@-logic-gate save.`

## Runs

| Command | What runs |
|---|---|
| `run` | property tests at 100,000 cases, Lean build and audit, 200,000 fresh shared cases, the small model with each protection off, the recorded runs and their damaged copies. TLA+ is checked by everystate; no Java starts |
| `run --full` | the same, and the large model; TLC on what everystate passed (the small and the large world, each recorded run; not the damaged copies, the switched-off protections or the planted faults); every planted fault, one damaged saved answer and run, a second check of the proofs by `leanchecker` |
| `run --full --there` | the same on another computer of the team's list, else here: [below](#on-another-computer) |
| `run --full --again` | runs it, although it has passed: only when you doubt that run itself, [never to accept work](#a-run-that-passed-counts) |
| `save` | writes the saved answers and runs into the project; the only command that writes there. The seed is fixed: saving twice changes nothing |
| `run --rule PAY-R1 --kind property` | one part while you work; both may be repeated. Kinds: `property`, `lean`, `cases`, `tla`, `runs`, `faults` |
| `run --seed 7` | the shared cases of an earlier report again |
| `run --base <ref>` | compares the rules with another commit; default: the merge base with `origin/main`. Nothing to compare with is exit 2: in a repository without that branch name one, such as `--base HEAD` |

### A run that passed counts

A `run --full` that a repetition cannot make better (exit 0, or 2 only for assumptions without a guard) counts for 24 hours on the computer
where you called it. For the same files, neighbours, `--rule`, `--kind`, `--seed`, gate and tools the section comes at once, in every
worktree and at every commit, and `Run` says when it ran. It is what this computer ran itself on exactly these files, and nobody's word. So
**whoever reviews or accepts work calls `run --full` without `--again`, and that is their own check.** For other random cases take the quick
`run`: minutes, not half an hour.

A variable that can change whether a test passes, such as `PYTEST_ADDOPTS`, `RUSTFLAGS` or `TZ`, makes it another run. How many jobs a build
has, where builds and caches go, how the output looks, and what `uv run` or `@PLUGIN@-build-slot` sets by itself do not.

### What a run does

A run works in one copy of the repository in the per-user cache, never in your checkout, so uncommitted changes are included and
planted faults leave no trace. The first line on stderr names the folder with the full output of each step. A `prepare` or `compile` step
waits for a slot of the `build-slot` skill, when that is installed, only if it builds: it calls `cargo`, `cmake`, `go`, `make` or `maturin`, or an
input of `prepare` names `maturin`, `setuptools-rust`, `scikit-build` or `meson-python`. A longer wait is said on stderr. Where the user's
systemd has a memory limit for all jobs (that skill's page), each check runs under it by itself, beside its own limit: do not wrap the gate.
While the jobs leave little room there, fewer checks run at once. While work on the computer waits for a processor (Linux), a suite or build
starts beside another only by the rule that `build-slot` has for one more build; the short runs of the TLA+ checkers and the tests of a
planted fault do not wait for that. One always runs, the wait does not count for a `timeout`, and a long one is said on stderr.
A check that is ended because the memory of all jobs was full, or that fails while another job is ended for it, runs once more, alone, and
that answer counts. When it happens again, the check is "not proved", and the others go on.
Only one TLC runs at a time, with a small heap. It starts for a model only when no rule of it is broken, but for those marked
`known_broken`. Without Java `run`, `save` and `changed` work as usual, and `run --full` says "not proved: the final check needs Java" for
the rules with a model, exit 2. In CI run it nightly, or by hand; it is not a required check.

**What a planted fault costs.** Its tests run only in the suites whose `files` hold them. The gate remembers, for all worktrees on a
computer, which test noticed a fault the last time: that one runs first, the others of the rule only when it misses the fault now. With
`only` a run of one test is small: files that the command names and that do not hold the test are left out, and `pytest` stops at the first
failure and takes one process for up to 50 cases, also with `-n 4`. When such a run gives no answer, the command runs as you wrote it.
The tests of a fault run side by side, and once each rule that has to notice it has a failed test, the others end where they are, with all
that they started. So a test must not trip over what an earlier run of it left in the project: let it write to a temporary folder.
A container that a test starts is no process of its own and goes on when the test is ended: start it in a way that it ends with the test, as
testcontainers does and `docker run` on the command line does not.
So give a suite with many files one command that names them, and name in `files` each file that holds a test.

**What runs is the file as it lies there**, with a fault, after it and in the next run, whatever a tool keeps of an older text. Python goes
by the length of a file and the whole second of its time. So a planted Python file gets empty lines at its end until it is as long as no
other text it had in this run, and its `__pycache__` is deleted. A project with a `go.mod` runs with `-count=1` in `GOFLAGS`, since go shows
an old result when only a file has changed that a program started by the test reads. Cargo builds in the copy, also when your settings name
one folder for all builds. Cargo, make and `tsc -b` go by which file is newer: when somebody sets the clock back while a fault is planted,
delete the copy, which holds the folder of the logs. A gate that is ended, also with its terminal, takes the fault out; on Linux the next run ends what one that was killed left.

**Neighbours.** What `Cargo.toml`, `pyproject.toml`, `package.json`, `go.mod` or `go.work` names by path in another repository
(`../library`), and what that one names, is copied too. It lies beside the project as it does here, and the copy of the project
is called like its repository. The gate only reads neighbours, and refuses a planted fault in one. The line `Neighbours` of the
report names each one with its commit, and says when it has uncommitted changes, or is not in the copy: it is in no git
worktree, or named by an absolute path. What `@PLUGIN@-build-slot` never sends for its name, such as `.env`, is not copied from
a neighbour. The `build-slot` skill beside this one finds them; without that skill none is copied.

### On another computer

`--there` goes with every `run`. It sends the project as it is now through the [build-slot](../../build-slot/SKILL.md#another-computer)
skill, and the report is the one you would get here, but for the time and "on another computer" in the line `Run`. It runs here, and
one line says why, when there is no list of computers, no remote `origin` (the list goes by its address) or no free place, and also
when something would not be the same there: a program that your manifest starts and that only this computer has, such as `go`; a file that
is never sent; a file that changed meanwhile; a `prepare` that fails there; crates that cargo cannot load there for a command with
`--offline`; a test that did not run there. All programs of the manifest count, also with `--rule` those that only another rule needs.

**A test that did not run there**, because it was skipped or is gone, may run here. That goes for the tests of the rules, of the saved answers
and runs, and of the assumptions. The check comes back before any planted fault, as soon as the suites that hold the test have ended, and does
not wait for the others. The line names the test and the reason that its suite gives. A test that fails or runs out of time there counts as it
does here. **So that the whole check runs there,** let `prepare` make what the tests need, such as the browser, and let the tests find it
without a variable that is set only in your shell.

- **The tools** have to be there once: `setup`, as the user of the builds, and Java. A missing one ends as it does here, with exit 2.
- **Fewer checks run at once** there, as many as the job has processors and memory for, and as the other builds there leave
  room for, so it may take longer. When its memory is full the whole run ends without a report, exit 2: then run it without `--there`.
  A `timeout` counts there as here.
- **The logs stay there.** The last lines of each failed check come back on stderr, before the report.
- **Every worktree starts clean:** what another one had built there is gone, so its first run builds all again. Variables that you
  set here do not go along: an adapter or a recorder that needs one fails there, and that reads like a fault of the code.
- Do not wrap this call, or any other of the gate, in `@PLUGIN@-build-slot`: the gate calls it.

## The report

These labels, once each, in this order; `package_lint.py` refuses another shape when the section is there. A project with
[neighbours](#what-a-run-does) has one more before `Run`: ``- **Neighbours:** `library` at <40-character sha> plus uncommitted changes``.

```text
## Logic proof
- **Holds:** `PAY-R1` (property, Lean), `OUT-R1` (property, TLA+)
- **Broken:** `PAY-R3`: <input>, expected <x>, got <y>
- **Not proved:** `OUT-R4` TLA+: time limit after 600 s; property tests pass
- **Assumed:** the gateway delivers a key once (guard: `test_contract_gateway_delivers_a_key_once`)
- **Planted faults:** 9 of 9 noticed
- **Rules changed:** `PAY-R2` wording: compare with the accepted plan or the issue
- **Run:** `@PLUGIN@-logic-gate run --full` at <40-character sha>: exit 1, 2 min 41 s; Lean 4.37.1, TLC 1.8.0, everystate 0.4.13; seed 7
```

`Run` ends with the tools that really ran: a TLA+ rule without `TLC` there has not had its final check.
