# TLA+: every order of events

A property test plays some stories of crashes and retries. TLA+ describes the steps, and a checker walks through **every**
order of them in a small world: which worker acts next, who dies when, whose lease ends. In a trial it found five broken promises
in a crash and retry protocol that no test of a single function can show.

Two checkers read the same files. **everystate**, one small native program, does every check of every run, in about one CPU second
and without Java. **TLC**, the reference, needs Java and runs only in `run --full`, on what everystate passed: the small world, the
full one and each recorded run. everystate is young and has missed mistakes in rare forms, so "holds" from a quick run is final only
after `run --full`. Where the two differ, TLC is right but for [one division](#write-it-so-that-both-checkers-agree), and the report
says that everystate did not find it.

The model is not the code. **Recorded runs** tie them together: the real worker runs behind ports that write down each event, and
the checker shows that every recorded run is a behaviour of the model. The first model in a trial was wrong in four places; the
recorded runs showed it. A model without them proves nothing about the code, so the gate demands them.

## The files (`assets/example/tla/`; a consumer: `assets/properties/go/tla/`)

| File | Holds |
|---|---|
| `Outbox.tla` | variables, one action per call through a port, a comment that names `file:function` for each, a switch per protection |
| `OutboxRules.tla` | the promises, one per rule ID. Statements only |
| `OutboxRun.tla` | reads a recorded run, one line per action. Keep its `Judge` and the words it prints: the gate reads them |
| `small.cfg` | the smallest world that can show each mistake, in seconds; every run |
| `full.cfg` | a larger world; `--full` |
| `run.cfg` | the module and limits for recorded runs: crash and slowness limits far away |
| `logic/outbox_world.py`, `outbox_record.py` | the ports that can fail, and the recorder. In Go and Rust they are in the test files |

## Steps

1. **List the steps.** One action is one thing that happens at once to the outside: a transaction, a send, a commit.
   [stack](stack.md) says which. Everything between two actions can be interrupted.
2. **Write the promises** from the rules: `OUT_R1 == \A j \in Jobs : delivered[j] <= 1`. A state that must never be: an invariant.
   Something that must happen (`<>`), or a change that must not (`[][...]_vars`): a property.
3. **Start with the smallest numbers** that can show the mistake: two workers, two or three jobs, one crash, one slow worker.
4. **Let everything bad happen between any two actions:** a crash, a lease that ends, a second worker, a repeated message.
5. **Give each protection a switch:** a constant that is `TRUE` for the code as it is (`Fence`, `Key`, `SendFirst`). For each rule
   the manifest names in `off` the switch that must break it. A rule that holds with its protection off does not test it.
6. **Ask for progress too.** A worker that does nothing breaks no "never" rule. Say what must happen sooner or later (fairness,
   `WF_vars`) for healthy steps only: a crash need not happen, and a dead worker does not come back.
7. **Record the real code.** Put the recorder behind the ports, never into product code. Write one JSON object per line
   (`{"event": "claim", "worker": "w1", "job": 1, "token": 1}`) at the moment the effect happens. Script the runs: calm, dies
   after each step, error although it worked, slow call, two workers.
8. **Damage them.** For each model the manifest lists four damaged copies, each of which must be refused: an event dropped, two
   swapped, a field changed, one doubled. Pick an event the model cares about.
9. Run `python3 $G run --kind tla --kind runs`, then `python3 $G save`: it writes the accepted runs into the project, and an ordinary
   test compares the real worker with them ([saved runs](manifest.md#saved-answers-and-runs)). None of this needs Java. Then `--full`,
   which does.

**A protection the code does not have yet** is a constant with the value `FALSE` in the `.cfg` files. The rule breaks: mark it
[`known_broken`](rules.md#a-bug-you-may-not-fix-now), or fix the code. Then run the model by hand with `TRUE`: the rule holds, so that
protection is the fix to propose. `off` shows nothing for a rule that is broken already, and the gate leaves it out.

To try things by hand, in the folder of the model:

```bash
T=${LOGIC_TOOLS:-${XDG_CACHE_HOME:-~/.cache}/@PLUGIN@-logic}
$T/everystate-* -config small.cfg OutboxRules.tla
java -cp $T/tla2tools.jar:$T/CommunityModules-deps.jar tlc2.TLC -metadir <a folder outside the repository> -config small.cfg OutboxRules.tla
```

## Reading a failure

| The report says | It means |
|---|---|
| broken "after `Claim`, `Send`, `Crash`, `Claim`, `Send`" | a story that breaks the rule; for a "never" rule the shortest one, for "sooner or later" often a long one. **Play it on the real code** with a script of moments. It breaks there too: a bug. It does not: the model is wrong |
| `<input>, expected <x>, got <y>; also broken in the TLA+ model` | the property test found it on the real code, and its input is shorter to read than the story |
| "the model never takes the action X" | X is impossible: a condition is too strict, so nothing about X was checked. This check waits while a rule of that model is broken, because a checker stops at the first broken rule |
| "it still passes with Fence = FALSE" | the rule, the switch or the world is too weak to show the mistake |
| "TLC found this, everystate did not" | a mistake that the quick run misses. It is real: treat it like any other, and look for one of the [forms to stay away from](#write-it-so-that-both-checkers-agree) |
| "everystate could not check it" | mostly an error in the model: read the reason. To be sure, ask TLC by hand with the command above. If TLC accepts the model, everystate cannot read that part: write it in a simpler form that both read |
| "the final check: TLC could not check it", "the final check of the recorded run `calm`: TLC ..." | everystate passed it, TLC refuses to read or evaluate it: often a key of another type, or `/\` and `\/` mixed in one list |
| "the final check needs Java" | nothing is wrong with the model. Install a JRE, or run `--full` where there is one |
| "TLC did not confirm the model: a rule is broken" | fix that rule first; TLC checks the whole model then |
| "RUN REFUSED at event 7" | the real code did something the model does not allow. Read that event: often the model is wrong; sometimes the code is |
| "the model accepts the run `calm` with drop" | `OutboxRun.tla` ignores a field, or the damage changed nothing that matters |

## Write it so that both checkers agree

- **One type for each kind of key.** Jobs are numbers everywhere or texts everywhere. `[held EXCEPT !["1"] = FALSE]` on a function
  whose keys are numbers stops TLC with a type error; everystate ignores the change and goes on, so the quick run can say "holds". A
  field of a recorded event becomes the model's type once, at the top of the run module: `Job == ToString(E.job)` when the model names
  its jobs by text and the recorder writes numbers, and only `Job` below.
- **One operator for each list.** A line that starts with `/\` inside a list of `\/` lines, in the same column, is an error for TLC;
  everystate reads it, as something you did not mean. Give the inner list its own column:

  ```tla
  Next ==
    \/ /\ ready
       /\ Send
    \/ Crash
  ```
- **Stay away from three rare forms:** a LET name for a primed value (`LET next == stock' IN`), `INSTANCE` inside a LET, and a function
  over all of `Nat` that is used with a prime. everystate 0.4.13 misses mistakes behind them, and only the full run finds those. Write
  the primed value out, put `INSTANCE` at the top of the module, and take a finite set such as `0..9`.
- **`EXTENDS Integers` where a number can be negative:** under `Naturals` alone TLC 1.8.0 says that `(0 - 1) \div 2` is 0, but it is -1,
  as everystate says, and TLC too under `Integers`.
- **Symmetry:** write `Permutations(Workers)` from the `TLC` module, with model values for the workers, not a set of your own. A symmetry
  set that a checker cannot use is ignored: TLC only warns, everystate says nothing, and the world stays as large as without it. Leave it
  out where a rule says "sooner or later": it can hide a violation there.

A warning of a checker is printed once on stderr. Read it: it is often a setting that does nothing.

## Common mistakes

- One action does two things, such as "send and mark done". Then the crash between them cannot happen in the model.
- Time as a number. Say "the lease may end now" instead: it covers every speed and keeps the world small.
- The model is more careful than the code: it checks a token that the code only logs. The recorded runs and the planted faults
  show it.
- The world grows and a checker does not finish, or needs more than its 1 GB of memory. Remove a worker or a job, not a bad event. A time limit means "not proved".
- The model is far from the code, so that the recorder needs its own logic. One team gave up trace checking after ten weeks for this
  reason. Keep one action per port call.
