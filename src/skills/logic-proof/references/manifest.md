# The manifest and the gate

`logic.json` lists the rules and how each one is checked. One per project folder; the gate reads it from the current folder.
Paths in it are relative to it. `python3 $G check` says everything that is wrong with it. Complete examples:
`assets/example/logic.json` (Python, everything), `assets/properties/*/logic.json` (other languages).

## Start in your own project

1. Write the rules ([rules](rules.md)).
2. Move the logic into a pure function (calculation) or behind ports (worker), if it is not there yet.
3. Write the property tests in the project's normal test folder, from the asset of your language. Rename the rule IDs.
4. A calculation: copy `assets/example/lean/` to `logic/lean/` and `assets/example/logic/payout_cases.py` to `logic/`, and write the
   adapter in the project's language (`payout_adapter` in the asset of your language). A worker: copy the `tla/` folder of the asset
   that is closest to `logic/tla/`.
5. Write `logic.json` in the folder where the test command runs. Take the asset's file and replace its rules; its `../../example/`
   paths become your `logic/` paths, and the generator runs from your own folder, so its command is only
   `["python3", "-m", "logic.payout_cases", "{count}", "{seed}"]`, without `dir`.
6. Add `.lake/`, `states/` and `.hypothesis/` to `.gitignore`. Commit `logic.json`, the models and `lake-manifest.json` if `lake` writes one.
7. `python3 $G check`, then `run`, then plant one fault per rule, then `run --full`.

Do not copy `logic_gate.py` into the project: run the one of the installed skill, so that a pull request cannot change its judge.

## Fields

A **command** is a list of words, `["go", "test", "./payout"]`, or `{"run": [...], "dir": "../other"}` for another folder. No shell:
no pipes, no variables. `timeout` is in seconds.

| Field | What it says |
|---|---|
| `covered` | globs of the product files the rules are about (`*` one folder, `**` any depth). A diff that touches none needs no gate |
| `prepare` | commands to run once per copy, again only when an input changes: `{"command": ["npm", "ci", "--ignore-scripts"], "inputs": ["package-lock.json"]}` |
| `compile` | commands that fail when the code does not compile. Needed for planted faults in product code |
| `tests` | the property test suites: `command`; `results` (`pytest`, `cargo`, `go`, `tap`, or `{"pass": "...", "fail": "..."}`, two regular expressions with `{test}`); `files` (the test files, which are statement files); `only` (words to add to run a single test, with `{test}`: makes planted faults faster); `timeout` |
| `lean` | `dir`, `modules` (all that must be audited), `statements` (`Rule.lean` and `Spec.lean`), `timeout` |
| `cases` | shared cases: `name`; `generate` (prints cases; gets `{count}` and `{seed}`); `product` and `model` (one JSON object per line in, one per line out); `outcome` (the field to count, default `outcome`); `outcomes` (each one that must appear, with its least number); `count` (default 200000); `timeout` |
| `tla` | per model: `name`, `dir`, `module` (the one with the promises), `statements`, `small` and `full` (configurations), `runs`, `timeout`, `full_timeout` |
| `tla[].runs` | `record` (writes `*.ndjson` into `{out}`), `module`, `config`, `damage`: at least one each of `drop`, `swap` (with the next event), `change` (needs `set`) and `double`; `run` is the file's name without `.ndjson`; `at` picks the first event with these values |
| `rules` | see below |
| `faults` | `id`, `file`, `find` (exact text, exactly once in the file), `replace`, `noticed_by`: rule IDs, `cases:<name>`, `runs:<name>` or `lean`. Every one named must notice it |
| `assumptions` | `text`, `guard`: `{"test": "<name of a test in the suites>"}` or `{"alert": "<name>", "file": "<file that defines it>"}` |

A rule: `id`, `rule`, `source`, `allowed`, `refused`, `tests` (its property tests), and where they apply:

- `package`: the package that builds it;
- `lean`: `statement`, `theorem`, `reached`, `cases` (the shared cases that tie the model to the code); without a proof yet
  `stuck` instead of `theorem` and `reached`;
- `tla`: `model`, `properties`, `off` (the constants to change so that the rule must break, `{"Fence": "FALSE"}`);
- `known_broken`: the link to the open issue. The gate then expects a failing check, and says so when the rule starts to hold.

## Runs

| Command | What runs |
|---|---|
| `run` | property tests at 100,000 cases, Lean build and audit, 200,000 fresh shared cases, the small model with each protection off, the recorded runs and their damaged copies |
| `run --full` | the same, and the large model, every planted fault, a second check of the proofs by `leanchecker` |
| `run --rule PAY-R1 --kind property` | one part while you work; both may be repeated. Kinds: `property`, `lean`, `cases`, `tla`, `runs`, `faults` |
| `run --seed 7` | the shared cases of an earlier report again |
| `run --base <ref>` | compares the rules with another commit; default: the merge base with `origin/main`. Nothing to compare with is exit 2: in a repository without that branch name one, such as `--base HEAD` |

It works in one copy of the repository in the per-user cache, never in your checkout, so uncommitted changes are included and
planted faults leave no trace. The first line on stderr names the folder with the full output of each step. Heavy builds wait
for a slot of the `build-slot` skill when it is installed. In CI run it nightly, or by hand; it is not a required check.

## The report

These labels, once each, in this order; `package_lint.py` refuses another shape when the section is there:

```text
## Logic proof
- **Holds:** `PAY-R1` (property, Lean), `OUT-R1` (property, TLA+)
- **Broken:** `PAY-R3`: <input>, expected <x>, got <y>
- **Not proved:** `OUT-R4` TLA+: time limit after 600 s; property tests pass
- **Assumed:** the gateway delivers a key once (guard: `test_contract_gateway_delivers_a_key_once`)
- **Planted faults:** 9 of 9 noticed
- **Rules changed:** `PAY-R2` wording: compare with the accepted plan
- **Run:** `logic_gate.py run --full` at <40-character sha>: exit 1, 2 min 41 s; Lean 4.37.1, TLC 1.8.0; seed 7
```
