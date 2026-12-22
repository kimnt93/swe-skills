# Lean 4: a proof for every input

A property test tries 100,000 inputs. A proof covers all of them and finds the exact edge of a rule. Use it for a pure
calculation: amounts, limits, rounding, allocation. Not for floats, text, time zones or anything with I/O.

A proof is about the **model**, not the code. Two things tie them together: the model follows the code line by line, and
200,000 fresh **shared cases** go through both. Without shared cases the proof says nothing about your code, so the gate
refuses a Lean rule without them.

## The files (`assets/example/lean/`)

| File | Holds | Rule for it |
|---|---|---|
| `lean-toolchain`, `lakefile.toml` | the pinned version; one library, one program | no Mathlib: it adds gigabytes; if a proof needs it, make the model simpler |
| `Payout/Rule.lean` | the shape of a rule: `applies`, `holds`, `Always`, `Reached` | copy it unchanged; the gate reads the two fields |
| `Payout/Model.lean` | the code, line by line, with a comment that names `file:function` | same order of steps, same names; whole numbers of minor units |
| `Payout/Spec.lean` | one `def PAY_R1 : Rule Request` per rule. Statements only | uses the input and the answer, never a helper of the model |
| `Payout/Proofs.lean` | `theorem pay_r1 : PAY_R1.Always` and `theorem pay_r1_reached : PAY_R1.Reached` | the type is exactly the statement, nothing added |
| `Main.lean` | reads one JSON object per line and answers with the model | same field names as the code's adapter |

`Always`: for every input the rule applies to, it holds. `Reached`: some input exists that it applies to; without it a rule
about nothing would pass.

## Steps

1. Copy the folder, rename `Payout`, write `Spec.lean` from the rules before the model.
2. Write `Model.lean` beside the open code file. Time, randomness and settings are inputs of the function.
   - `/` and `%` on `Int` round down when the divisor is positive (`-7 / 2 = -4`); Go, Rust and TypeScript cut toward zero.
     Refuse negative inputs before you divide, or write out the code's own way (`Int.tdiv`, `Int.tmod`).
   - A type that can overflow: make "it fits" a rule and check it in the code, or list it as an assumption.
3. Write the two adapters and the generator (`assets/example/logic/payout_cases.py`, `payout_adapter.py`). The generator must
   meet each limit exactly and one unit beside it, and reach every outcome; state the least number of each in `outcomes`.
4. Run `python3 $G run --kind cases` before you prove anything. A difference means the model is wrong, or the code is.
5. Prove. Useful without Mathlib: `omega` (whole numbers, `+`, `-`, comparisons, multiplication by a number), `decide` (small
   finite questions), `split` and `rcases` (one case per branch), `simp only [names]`. Multiplying two variables is
   beyond `omega`: use `Int.mul_ediv_add_emod`, `Int.le_ediv_iff_mul_le`, `Int.mul_le_mul_of_nonneg_right`. First prove what
   the answer looks like in each branch, then each rule from that, as `cases_of` in the example does.
6. `python3 $G run --kind lean --kind cases`.

To try things by hand, with the gate's own cache:

```bash
T=${LOGIC_TOOLS:-${XDG_CACHE_HOME:-~/.cache}/@PLUGIN@-logic}
cd lean && ELAN_HOME=$T/elan PATH=$T/elan/bin:$PATH lake build
```

## When a proof does not go through

1. Look at the goal that is left and turn it into numbers. **Run them on the real code first.** The rule breaks there: it is a
   bug, report it. It does not: the model or the statement is wrong.
2. The rule is false on purpose at one edge: the rule is wrong, not the proof. Change it the way [rules](rules.md) says.
3. You can show it is false: write `theorem pay_r1 : ¬ PAY_R1.Always`. The gate then reports the rule as broken.
4. Still stuck after an honest try: in `logic.json` replace `theorem` and `reached` by `"stuck": "<what is missing>"`. The report
   says "not proved", and the property tests still count. Never use `sorry`.

## What the gate refuses

`lake build` succeeds with all of these, so a green build is no proof:

- `sorry`, `native_decide`, a new `axiom`, and every axiom except `propext`, `Classical.choice` and `Quot.sound`;
- a theorem whose type is not exactly the statement in `Spec.lean`, or a statement that nothing settles;
- a rule that applies to no input;
- a changed meaning of a built-in through `implemented_by` or `extern`.

**Do not assume things into a theorem.** A condition belongs in `applies`, where a reader sees it. Two conditions that contradict
each other make everything provable: one trial reported 104 results, partly empty, until somebody tried to prove `False`.
