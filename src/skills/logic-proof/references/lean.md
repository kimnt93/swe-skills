# Lean 4: a proof for every input

A property test tries 100,000 inputs. A proof covers all of them and finds the exact edge of a rule. Use it for a pure
calculation: amounts, limits, rounding, allocation. Not for floats, text, time zones or anything with I/O.

A proof is about the **model**, not the code. Two things tie them together: the model follows the code line by line, and
200,000 fresh **shared cases** go through both. Without shared cases the proof says nothing about your code, so the gate
refuses a Lean rule without them.

## The idea in one small piece

```lean
/-- `src/seats.py`, line by line: how many of the seats asked for somebody gets. -/
def seats (asked free : Int) : Int :=
  if asked ≤ 0 then 0
  else if asked ≤ free then asked
  else free

/-- SEAT-R1: never more seats than are free. For every number there is, not for 100,000 of them. -/
theorem seat_r1 (asked free : Int) (h : 0 ≤ free) : seats asked free ≤ free := by
  unfold seats
  omega
```

`omega` settles whole-number questions by itself. Change `else free` to `else free + 1` and the file no longer compiles: the
proof is the check. **The product keeps its own version of `seats`, in its own language; both answer the same cases**, and that
is what makes the proof say something about the product.

Comparing the two versions is not enough. Tried with such a pair and 100,000 random cases: all three wrong versions passed.

| What was wrong | What catches it |
|---|---|
| the proof rests on an invented `axiom` | the audit: [what the gate refuses](#what-the-gate-refuses) |
| both versions always answer 0, because the only rule was "never too much" | the least number of each outcome in `outcomes`, and a rule that says what the code [must do](rules.md#how-to-find-them) |
| the rule's condition fits no input, so it says nothing | `Reached`: the proof that some input meets it |

**What no check sees.** `if asked == 7_654_321: amount -= lot` in the product passed everything: property tests, proof, 200,000 shared
cases, saved answers. Only reading finds such a branch: [compare code and model branch by branch](review.md#read-in-this-order), and
[list the lines no rule test reaches](property-tests.md#lines-no-rule-test-reaches).

## The files (`assets/example/lean/`)

| File | Holds | Rule for it |
|---|---|---|
| `lean-toolchain`, `lakefile.toml` | the pinned version; one library, one program | no Mathlib: it adds gigabytes; if a proof needs it, make the model simpler |
| `Payout/Rule.lean` | the shape of a rule: `applies`, `holds`, `Always`, `Reached` | copy it unchanged; the gate reads the two fields |
| `Payout/Model.lean` | the code, line by line, with a comment that names `file:function` | same order of steps, same names; whole numbers of minor units |
| `Payout/Spec.lean` | one `def PAY_R1 : Rule Request` per rule. Statements only | uses the input and the answer, never a helper of the model; for a [history](#a-state-that-many-calls-change) also `step` and `play` |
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
   It must also reach the largest amounts the code may meet: the example stops at 10^12, so a `float` in the middle of the
   calculation passes everything there, because it is exact up to 2^53, about 9 * 10^15.
4. Run `python3 $G run --kind cases` before you prove anything. A difference means the model is wrong, or the code is. They
   agree: `python3 $G save` writes 500 of the cases with the model's answers into the project, and an ordinary test compares the
   code with them, without Lean ([saved answers](manifest.md#saved-answers-and-runs)).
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

## A state that many calls change

One answer per input is not enough for a stock, a balance or a counter: the mistake sits in a **history**. Model the state, one
call, and a fold over all calls. One call keeps the promise, so every history does; a promise that is false has a short history that shows it.
The input of the rule is the history, `Rule (List Call)`; `Rule` comes from `Rule.lean`.

```lean
/-- The bikes of one station. Every call changes this state. -/
structure Station where
  free : Int
  lent : Int

inductive Call where
  | take
  | bring

/-- `src/station.py`, one branch per call. -/
def step (s : Station) : Call → Station
  | .take => if s.free ≤ 0 then s else ⟨s.free - 1, s.lent + 1⟩
  | .bring => ⟨s.free + 1, s.lent - 1⟩ -- nobody asks whether a bike is lent

/-- The station after a whole history of calls. -/
def play (s : Station) (calls : List Call) : Station := calls.foldl step s

/-- BIKE-R1: no bike appears from nowhere, and none is lost. -/
def BIKE_R1 : Rule (List Call) where
  applies _ := True
  holds calls := (play ⟨3, 0⟩ calls).free + (play ⟨3, 0⟩ calls).lent = 3

/-- BIKE-R2: never more free bikes than the 3 of the station. -/
def BIKE_R2 : Rule (List Call) where
  applies _ := True
  holds calls := (play ⟨3, 0⟩ calls).free ≤ 3

/-- One call keeps the promise ... -/
theorem step_keeps (s : Station) (c : Call) :
    (step s c).free + (step s c).lent = s.free + s.lent := by
  cases c <;> grind [step]

/-- ... so every history does, from any start. -/
theorem play_keeps (calls : List Call) : ∀ s : Station,
    (play s calls).free + (play s calls).lent = s.free + s.lent := by
  induction calls with
  | nil => intro s; rfl
  | cons c rest keeps => intro s; rw [← step_keeps s c]; exact keeps (step s c)

theorem bike_r1 : BIKE_R1.Always := fun calls _ => play_keeps calls ⟨3, 0⟩
theorem bike_r1_reached : BIKE_R1.Reached := ⟨[.take], trivial⟩

/-- BIKE-R2 is false: bring a bike nobody took. -/
theorem bike_r2 : ¬ BIKE_R2.Always := fun always =>
  absurd (always [.bring] trivial) (by simp [BIKE_R2, play, step])
theorem bike_r2_reached : BIKE_R2.Reached := ⟨[.bring], trivial⟩
```

A statement about histories may use `step` and `play`, because they are the code itself. It uses no other helper of the model: what it
counts or looks up in the calls, it counts and looks up for itself.

The shared cases of such a model: one line is a whole sequence of calls, and the answer holds the result of each call and the state at
the end. Its `outcome` is the answer of the last call, or one word for what happened in the history, such as `over` or `empty`.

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
