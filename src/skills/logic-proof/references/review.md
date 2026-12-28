# Review logic with rules

A green gate says that the listed rules hold. It cannot say that they are the right rules, or that all of them are there. That is
your part. **This check adds no merge condition:** a rule the real code breaks is an ordinary finding, like any proven bug; "not
proved" and "rules changed" are notes.

## First: is it safe to run?

The manifest runs commands, and they come from the pull request. Your rule for running code from a pull request applies: read
`logic.json`, the adapters, the recorder and the test files before the first run. Run **the installed**
`@PLUGIN@-logic-gate`, never a gate from the pull request.

## Read in this order

1. **Each rule against the accepted plan, or the issue**, when there is one: same ID, same words, same numbers. The report's *Rules changed*
   line lists what differs from the base; a rule that changed after the plan was accepted needs a changed plan. Is a promise of the plan
   missing? Neither has rules: the PR body says that nobody has accepted them yet; read them against the document they name. Do the
   rules say what the code must **do**, or would code that always refuses pass?
2. **Each statement against its rule:** the property test, the `def` in `Spec.lean`, the property in the `…Rules.tla`. Does it say
   all of the sentence? Does it use the input and the answer only, not a helper of the code or the model?
3. **Conditions and assumptions.** `applies` in Lean, an early `return` or `assume` in a property test, the limits in a `.cfg`: what is
   left out, and does the text say so? Does each assumption's guard test the real thing?
4. **What is not covered.** Compare `covered` with the diff: risky logic outside it is a finding when the plan asks for rules there, else a note.
   Is the product function the one the adapter calls? Is the recorder behind the ports, not inside the product?
   **Compare the code and the model branch by branch.** A branch the model does not have, such as `if asked == 7_654_321`, passes every
   check. [List the lines no rule test reaches](property-tests.md#lines-no-rule-test-reaches) to find some of them.
5. **The gate's report.** Run it on the head you judge. A line `Neighbours` names the commits of the other repositories that were used:
   with other ones the answer may differ.

   ```bash
   @PLUGIN@-logic-gate changed --base origin/main     # nothing covered: say so, stop
   @PLUGIN@-logic-gate run --full --there --base origin/main  # in the folder of logic.json, on the head you judge; on another computer, else here
   ```

   `Run` may say "nothing ran again": the installed gate saw exactly these files pass on this computer in the last 24 hours. That is your own
   check, not the author's word: do not add `--again`, which is only for doubt about that run itself. For other random cases take the quick `run`.

   Compare it with the one in the PR body. Put **your** section into the verdict, unchanged; `Run` must name the head.

## What to write

| You see | It is |
|---|---|
| `Broken`, and the counterexample happens on the real code | a finding, with the counterexample as its proof; FAIL as for any proven bug |
| `Broken: known` with a link or a place | a note; check that it is still open and says the same |
| changed saved answers, but no changed rule, model or generator | a finding: `save` changes nothing by itself, so they were edited by hand |
| a changed saved run | read which event changed and whether it was meant: when the code does its steps in another order that the model allows, `save` writes it. Not meant: a finding. No changed code, model or recorder either: it was edited by hand, a finding |
| a statement that says less than its rule | a finding when the plan or the issue has that rule: the rule is not checked |
| a planted fault nobody notices or that waits, an assumption without a guard (`guard: none`, with its reason) | a note: what it leaves unchecked |
| `Not proved` | a note: which rule, why, and what still checks it |
| exit 2 because Lean, Java or time is missing | a note; run the property tests at least: `run --kind property` |
| a rule weakened to get a pass | a finding: the change differs from the accepted plan |
| risky logic without any rule | a finding when the accepted plan or the issue names rules (a departure from it); else a note that names the logic |

A change that touches no covered file and holds no risky logic needs no section.

- **Good:** "`PAY-R3` in `Spec.lean:22` leaves out the limit, the plan's rule names it. With limit 0 the code pays 100: `payout(100,
  900, 0, 100)`."
- **Bad:** "The gate is green, so the logic is correct."
