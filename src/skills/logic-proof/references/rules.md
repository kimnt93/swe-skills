# Write the rules

A rule is one promise of the code that somebody can check. The rules come first, because everything else is only as good as
they are: a proof of a wrong rule proves the wrong thing.

## One row per rule

| ID | Rule | Source | Allowed | Refused | Check | Package |
|---|---|---|---|---|---|---|
| `PAY-R1` | A payout is never more than was asked for, than the balance, or than the limit. | payouts.md, 1.1 | asked 500, balance 900, limit 300, lot 100: pays 300 | the same request: pays 400 | property, Lean | `PAY-04a` |
| `PAY-R3` | The payout is the largest number of whole lots that R1 allows. | payouts.md, 1.3 | asked 250, lot 100: pays 200 | the same request: pays 100, or nothing | property, Lean | `PAY-04a` |

- **ID:** a short area in capitals and `R` with a number: `PAY-R1`. It appears in the test name, the Lean statement, the TLA+
  property and the report, so a reader can follow one promise through all of them.
- **Source:** the document and paragraph, the issue, the law. No source: ask who can decide it, or write "decided in this
  plan" so that accepting the plan decides it.
- **Allowed and refused:** real numbers, one case each. Put the edge there, not the easy middle.
- **Package:** the package that builds it. The plan's linter wants its ID in backticks.

## How to find them

1. **Read the document before the code.** Rules copied from the code repeat its mistakes.
2. Ask of every number: what is the largest, the smallest, exactly the limit, one unit beside it, zero, negative?
3. Ask of every step: what if the process dies right after it, it runs twice, it runs late, another replica does it too?
4. Say what the code **must do**, not only what it must not. "Never above the limit" is met by code that always answers 0, so
   add "pays the largest allowed amount". For a worker, "never twice" needs "every job is done sooner or later".
5. One promise per rule. Two promises in one rule hide the second mistake behind the first. A sentence of a document that makes two
   promises becomes two rules with the same source; "word for word" is about rules with an ID in an accepted plan or issue.
6. Look for two rules that cannot both hold, before you build. Ask then; do not pick one quietly.

Rules by kind of code are in [property tests](property-tests.md#rules-worth-stating-by-kind-of-code), and by building block in
[stack](stack.md).

## Good and bad

- **Good:** "Only the worker with the latest lease of a job marks it done. Refused: the worker with lease 1 comes back after
  lease 2 was given, and the job becomes done."
- **Bad:** "Leases work correctly under concurrency." Nobody can write the case that breaks it.
- **Good:** "The parts add up to the total exactly; no part differs from its exact share by one unit or more. Refused: 100 in
  three equal parts gives 33, 33, 33."
- **Bad:** "Rounding errors are small."

## Keep the statement apart from the code

Write each statement on its own, in terms of the input and the answer. Never call the product's helper functions, or the
helper functions of the model, in a statement: a mistake in the helper then changes the promise too, and nothing notices.
Measured in a trial: statements that reused the model's helpers caught 7 of 12 planted faults; the same rules written on their
own caught 11. The one exception is a [history of calls](lean.md#a-state-that-many-calls-change).

## After the plan is accepted

The rules are frozen. The gate lists every rule, statement, assumption and planted fault that differs from the base, and the
reviewer compares that list with the plan or the issue. A rule turns out to be wrong: say so in the issue, get the plan changed, then change
the rule. Never edit it to make a check pass.

Without a plan the rules of the issue count in the same way. Rules that you wrote yourself in `logic.json` are accepted by nobody
yet: the PR body says so in one line.

## A bug you may not fix now

Mark the rule `"known_broken": "<link to the open issue, or the place where it is written down>"` in `logic.json`. The gate then expects the
check to fail, shows the rule as broken with the link, exits 0 for it, and tells you when to remove the mark.

Mark its property test too, or `make verify` stays red. An ordinary run then skips the test and prints the link; the gate runs it, because
the gate sets `LOGIC_CASES`:

| Language | The mark | Comes from |
|---|---|---|
| Python | `@known_broken("<link>")` above `@every(...)` | `logic/every.py` |
| Go | `cases.KnownBroken(t, "<link>")` as the first line of the test | `internal/cases` |
| Rust | `#[ignore = "known broken: <link>"]` | cargo; the command in `logic.json` ends with `-- --include-ignored` |
| TypeScript | `"<link>"` as the last argument of `rule(...)` | `context.skip` in the test file |

`pytest -rs`, `go test -v`, `cargo test` and `vitest run --reporter=verbose` print the link. Both marks go away with the fix.

**When the rule has a model, the two marks are not enough.** A model describes the code as it is, the bug included. With the right
model beside the wrong code, the saved answers stay red and the gate exits 1, because code and model differ. So:

1. Put the bug into the model too.
2. Refute the rule in Lean, `theorem pay_r1 : ¬ PAY_R1.Always`, or leave the missing protection `FALSE` in TLA+.
3. Run `python3 $G save`. The gate then shows the rule as `known` and exits 0, and the ordinary tests pass.

The fix changes code and model together, proves the rule, removes the marks and runs `save` again. Until then the test of the saved answers
turns red for whoever fixes the bug, on purpose. So write into the bug's issue what the fix has to change: the model, the refutation, both
marks, then `save`.

**Write the same rule once more, with its own ID, for every case in which the known bug plays no part.** A known broken rule catches nothing
new: one failing check is enough for `known`, and its planted faults wait. The second rule must hold, and it carries the planted faults.
Example: `R1`, "never more captured and held than was deposited", is broken because a hold can be released twice; `R8` is `R1` for every
history in which no hold is released twice.
