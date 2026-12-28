---
name: logic-proof
description: "Prove risky logic, or write and review it: amounts, limits, rounding, state changes, retries, duplicates, permissions. Property tests, Lean, TLA+, formal verification, a logic.json; a PR report that blocks no merge."
compatibility: "Python 3.11+ on Linux or macOS runs the gate. `@PLUGIN@-logic-gate setup` puts Lean 4.37.1 and two TLA+ checkers (everystate 0.4.13 for every run, TLC 1.8.0 for the last word in `run --full`), about 3.4 GB, into one per-user cache. Only TLC, so only `run --full` with a TLA+ model, needs Java 11 or newer. Property tests and saved answers need none of them. The assets use uv, Go 1.23+, Rust 1.85+ and Node 24+."
metadata:
  group: process
  summary: "State the rules of risky logic, prove them on the real code, report in one section"
  version: "1.0"
---

# Logic proof

The goal: whoever reads the pull request sees which promises the code makes, which of them are shown to hold, and which are
not. A test you thought of checks one case. These checks look for the case you did not think of.

`@PLUGIN@-logic-gate` not found? Run `python3 <this skill>/scripts/logic_gate.py` with the same words. `<this skill>` is the
folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder `github` beside it, or `<prefix>-github` in an
install whose folders carry a prefix.

## Is it risky logic?

Yes, when a wrong result loses money, repeats or loses an action, breaks saved state, or lets someone in: amounts, limits,
rounding, allocation, state changes, retries, leases, duplicate messages, permissions. Then do all steps below, in every
pipeline.

No for screens, plain create/read/update/delete, how good a statistical model is, and speed. Stop here.

## Where the checks sit

| Layer | What it holds | Checks |
|---|---|---|
| domain (no I/O, no clock) | amounts, limits, rounding, state changes | property tests, and Lean with shared cases, call it directly |
| application (use cases behind ports) | the order of steps: save, lock, send, commit | property tests with crashes, and TLA+ with a recorder **behind the ports**, so product code does not change |
| adapters | PostgreSQL, Redis, Kafka, HTTP | the live tests of the language skill; what they rely on goes under `assumptions` |

Logic that sits in a handler or an adapter is moved to the domain first. That is the fix, not a reason to skip the check.

## Steps

Read only the pages for your own kind of logic: a pure calculation needs no TLA+ page, a worker that calculates nothing no Lean page.

1. **Write the rules before the code**, from the document, not from the code. One row each: ID, the rule, its source, one
   allowed and one refused case with numbers, the check, the package. The architect writes them in the plan; without a plan,
   whoever writes the issue. Neither has them, or some are missing: take those that are there word for word, write the missing ones
   in `logic.json`, and one line in the PR body says that nobody has accepted these yet. An accepted plan freezes them. Read [rules](references/rules.md).
2. **Pick the check** by the kind of logic:

   | The logic | Checks |
   |---|---|
   | every risky rule | [property tests](references/property-tests.md) on the real code |
   | amounts, limits, rounding, allocation (a pure calculation) | + [Lean 4](references/lean.md): a proof for every input, and shared cases that tie the model to the code |
   | a state that many calls change (stock, a balance, a counter) | property tests on random sequences of calls, checked after each call; + [Lean 4](references/lean.md#a-state-that-many-calls-change): every step keeps the promise, so every history does |
   | crash, retry, lease, duplicate or reordered messages | + [TLA+](references/tla.md): a model, and recorded runs of the real code checked against it |
   | a small finite state machine or a permission table | a test over every case, listed as the rule's property test |
   | totals over a whole day | + the `replay-test` skill |
   | floats, statistics, machine learning, dataframes | property tests with a stated tolerance; no Lean |
   | whole-number or `unsafe` Rust | Kani, optional ([other tools](references/other-tools.md)) |

3. **Build the checks** from `assets/` and list them in the project's `logic.json`
   ([manifest](references/manifest.md): every field, and how to start in your project). For Kafka, PostgreSQL, Redis, HTTP
   and scheduled jobs start at [stack](references/stack.md).
4. **Run the gate** in the folder of `logic.json`:

   ```bash
   @PLUGIN@-logic-gate setup            # once per machine, only for Lean and TLA+; `setup --check` says what is missing or old
   @PLUGIN@-logic-gate check            # the manifest only
   @PLUGIN@-logic-gate save             # writes what the model answers into the project, for its own tests; again after a change on purpose
   @PLUGIN@-logic-gate run              # the quick set: a few minutes
   @PLUGIN@-logic-gate run --full --there   # also the large model, TLC's word on every TLA+ result (needs Java), a second proof check, every
                                        # planted fault; on another computer of the team, else here
   @PLUGIN@-logic-gate changed          # does this diff touch a covered file? If not, no gate is needed
   ```

   TLA+ has two checkers: everystate answers in every run, in about a second; TLC confirms what it passed in the full run, and is
   right where they differ. So "holds" for a TLA+ rule is final only after `run --full`. For 24 hours a `run --full` that passed on this
   computer is shown again for the same files, and counts as the own check of whoever reviews or accepts the work, without `--again`: that
   is only for doubt about the run itself. For other random cases take the quick `run`.

   A rule breaks: run its counterexample on the real code. It happens there: fix the code; when your task is only to check,
   report it and leave the code alone. It does not happen there: fix the model.
   **Never weaken a rule, a generator or a time limit to get a pass.**
5. **Report.** Paste the printed `## Logic proof` section into the PR body, unchanged. "Not proved" is an honest result: say
   why. A risky change with no rules at all is not finished.

After a change to covered code, or on a schedule: [maintain](references/maintain.md). When you review:
[review](references/review.md).

**The gate adds no merge condition.** Exit 0: every rule holds and every safeguard passed. Exit 1: a rule is broken or a
safeguard failed. Exit 2: something is not shown, because of a time limit, a missing tool, nothing to compare with, or an assumption without
a guard; the last one stays until somebody guards it, on purpose, and stops nothing. A rule the real code breaks is an ordinary review finding; "not proved" and "rules
changed" are notes for the reader.

## Good and bad

- **Good:** "`PAY-R3`: the payout is the largest number of whole lots that the balance and the limit allow. Source:
  payouts.md, 1.3. Allowed: asked 250, lot 100: pays 200. Refused: the same request pays 100." It says what the code must do,
  and a wrong answer is easy to recognise.
- **Bad:** "The payout is calculated correctly and never negative." Code that always pays 0 meets it.

## Assets

| Copy | What it is |
|---|---|
| `assets/example/` | a complete project in Python: `payout` (property tests, Lean, shared cases, saved answers) and an `outbox` worker (crash tests, TLA+, recorded and saved runs), with `logic.json`, planted faults and an assumption |
| `assets/properties/go/` | the same two in Go, and a Kafka consumer that writes to PostgreSQL with its own TLA+ model |
| `assets/properties/rust/` | the same two in Rust |
| `assets/properties/typescript/` | `payout` with fast-check, for web and mobile code that must calculate |
| `assets/properties/polars/` | a data pipeline: no look-ahead, a day that runs twice, parts or all at once |

## Before you open the PR

- [ ] Every risky rule has an ID, a source, an allowed and a refused case with numbers, and a property test that names it.
- [ ] The property tests run in the project's normal test suite (`make verify`), and read their number of cases from `LOGIC_CASES`.
- [ ] I saw each check fail: `run --full` notices every planted fault, and there is one for each rule.
- [ ] Every counterexample was run on the real code.
- [ ] The rules are those of the accepted plan or of the issue, word for word, when there is one; else the PR body says that
      nobody has accepted them yet.
- [ ] `save` ran after the last change on purpose, and what it wrote is committed.
- [ ] `run --full --there` ran on the committed head; its section is in the PR body, unchanged.
