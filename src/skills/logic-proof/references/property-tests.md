# Property tests

A property test draws many inputs, runs the real code on each and checks one rule. Every risky rule has one. It comes first,
because it is the cheapest check and it runs the real code. Measured in a trial on a 287-line limit check: property tests
found every broken rule, each in under 4 seconds, and noticed 9 of 9 planted faults; the code's own unit tests noticed 4.

## They are ordinary tests

They live in the project's test suite and run with `make verify` with a small number of cases, in a few seconds. The gate runs
the same tests with 100,000 cases through one environment variable, `LOGIC_CASES`. One fault in a trial showed only at case
20,949, so do not lower that number.

| Language | Library | Start from | How it reads `LOGIC_CASES` |
|---|---|---|---|
| Python | Hypothesis, with pytest | `assets/example/tests/` | `@every(cases)` of `assets/example/logic/every.py`; copy that file |
| Python, dataframes | the same, polars | `assets/properties/polars/` | one table holds 50 cases: a call on a small table costs as much as one on a big table |
| Go | `pgregory.net/rapid` | `assets/properties/go/` | `internal/cases`: `TestMain` sets the flag `rapid.checks` |
| Rust | `proptest` | `assets/properties/rust/` | `ProptestConfig { cases, .. }` from the variable |
| TypeScript, also Expo | fast-check, with vitest | `assets/properties/typescript/` | `numRuns` from the variable |

## How to write one

1. **One test per rule**, named after it: `test_pay_r1_…`, `TestPayR1…`, `pay_r1_…`, `PAY-R1 …`. Shrinking (the library makes a
   failing input smaller) merges two mistakes into one report when a test checks two rules.
2. **Start the failure message with the rule's ID:** `PAY-R1: asked 1, balance 0, limit 0, lot 1, expected at most 0, got 1`. The
   gate copies this line into the report.
3. **Draw what matters.** Amounts drawn freely almost never meet a limit exactly. Draw whole lots, one unit beside them, and
   "the same as the one before"; draw small numbers and a few odd ones; draw zero, negative and very large values.
4. **Check the answer against the inputs**, not against a second copy of the code.
5. **Run the rule's own cases first:** its allowed and its refused case from `logic.json`, as fixed examples, every time. The helper
   `rule` (or `every`) of each example does it.
6. **Let the library shrink and say what it found.** Do not catch the failure yourself, and do not switch shrinking off. What each one
   prints without your help:

   | Library | Prints | The same failure again |
   |---|---|---|
   | Hypothesis | the smallest input it found, no seed | add the input as a fixed case |
   | rapid | the seed, and a file in `testdata/rapid/` | `go test ./payout -run <test> -rapid.seed=<seed>` |
   | proptest | the smallest input, no seed | add it as a fixed case; `PROPTEST_RNG_SEED=7` makes a whole run repeatable |
   | fast-check | the seed, the path and the input | `{ seed, path }` in the options of `fc.assert` |

   In TypeScript write `await fc.assert(...)`: without `await` the test passes although the property failed.
7. The library usually costs more than the code. When 100,000 cases take longer than a minute, draw one number and calculate the
   input from it, and put many cases into one example, as `every.py` and the polars tests do. Keep their `phases` too: they shrink, and
   leave out only Hypothesis's last phase, `explain`, which tries hundreds of changes of the smallest example: minutes with many cases in one.
8. **See it fail.** List a planted fault for each rule in `logic.json`. A fault that nothing notices is a hole in the rules or the
   generator: fix that, not the fault. In the polars example such a fault showed that every table came in day order, so a
   missing sort was invisible. A fault that one run notices and the next one does not: add the case that showed it as a fixed case.

For a use case behind ports (a worker, a consumer) the input is a **script of moments**: at each call the process lives, dies
before or after it, gets an error, gets an error although the call worked, or is so slow that its lease ends. The world behind
the ports plays the script with the real code, then lets healthy workers finish. See `outbox` in every language.

For a state that many calls change (a stock, a balance) the input is a **sequence of calls**; check the promise after each one. Draw
few IDs, one to three, so that the calls meet; and draw moments exactly at a time limit and one unit beside it.

## Lines no rule test reaches

A branch for one single value passes every check here. List the lines of the covered files that the rule tests never reach, and
read each one: is it a rule nobody wrote? These commands were run on the examples, with such a branch planted; each named its line.

| Language | Command | Needs |
|---|---|---|
| Go | `go test -coverprofile=cover.out ./payout`, then `awk '$NF == 0' cover.out` | nothing more |
| Python | `python -m coverage run --branch --include='shop/*' -m pytest tests`, then `python -m coverage report -m` | the package `coverage` |
| Rust | `cargo llvm-cov --test payout_rules --show-missing-lines` | `cargo-llvm-cov`, and `llvm-tools` from rustup |
| TypeScript | `npx vitest run --coverage --coverage.include=src/payout.ts --coverage.reporter=text` | the package `@vitest/coverage-v8`, in vitest's version |

A line that is reached is not a line that is checked, so this finds only part of the holes.

## Rules worth stating, by kind of code

| Kind | Rules |
|---|---|
| a calculation | the exact result at each edge; it does enough, not only not too much; more input never gives less output, where that is true |
| a limit | never above it; exactly at it is allowed (or not: say which); zero, negative and missing are refused; using it up in two steps is the same as in one |
| rounding | direction and unit; never in the wrong party's favour; the difference to the exact value is below one unit |
| an allocation | the parts add up to the total exactly; each is less than one unit from its exact share; the order of the parts does not change who gets the remainder |
| a parser and its reverse | write then parse gives the same value; parse then write gives the same text, or its normal form; broken input is an error, never a crash or a wrong value |
| a state machine | every change that is not allowed is refused and changes nothing: test every state with every event; a final state stays final |
| a permission table | every role with every action, against the table in the document; an unknown role or action is refused |
| an API call repeated with the same key | the second call has no further effect and gives the first answer; the same key with another body is refused |
| a consumer, a job, a retry | twice has the effect of once; every item is handled sooner or later; "done" is saved only after the effect ([stack](stack.md)) |
| a data pipeline | no look-ahead: changing later rows changes no earlier output; a partition that runs twice is replaced, not added; in one go or in parts gives the same result; a missing value stays missing |

## Exact numbers

Money and quantities are whole numbers of the smallest unit, or decimals; never floats. Shared cases and the Lean model use
whole numbers, so convert at the edge of the adapter, and refuse a value that is not a whole number of units.

| Language | Type | To whole units | Watch |
|---|---|---|---|
| Go | the project's decimal type, or `int64` units read from `numeric` | multiply by 10^scale and check that nothing is left | `int64` overflows silently: bound the inputs, or use `math/big` |
| Python | `Decimal`, or `int` | `int(x.scaleb(2))` after checking `x == x.quantize(Decimal("0.01"))` | `quantize` rounds half to even unless you name a mode; the context's precision (28 digits) also applies |
| Rust | `rust_decimal`, or `i64`/`i128` | `checked_mul`, then `fract().is_zero()` | `round_dp` rounds half to even; integers panic in debug and wrap in release: use `checked_*` |
| TypeScript | a decimal string from the API, `bigint` to calculate | split the string at the point | `number` is a float; `bigint` division cuts toward zero, also for negative values |

PostgreSQL's `round(numeric)` rounds half away from zero, so the database and the code can differ by one unit: name the mode in the
rule and round in one place. What a library does on its own is an **assumption**: guard it with a contract test that states its
rounding on 0.5, 1.5, 2.5 and their negatives.

**Floats, statistics, machine learning:** state the tolerance in the rule with its reason ("sums within 1e-9 of each other,
because the order of additions differs"), compare counts and keys exactly, and draw missing values, zeros and very different sizes.
