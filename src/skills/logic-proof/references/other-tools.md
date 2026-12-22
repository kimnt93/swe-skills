# Other tools

What else exists, and when to take it instead. As of 2026-12-22. **Measured** means tried on real code in our own trials; **read** means taken from
its documentation or a paper, not tried here. The gate runs none of these; list one as a property test suite when its command prints
one line per test.

| Tool | What it gives | For | Against | Take it when |
|---|---|---|---|---|
| **Kani** (Rust) | every input up to a bound, on the real Rust code: panics, overflow, `unsafe`, assertions | the code itself is checked, no model | measured: with a decimal type no answer in ten minutes; stand-ins for it hid 1 of 9 planted faults. Read: no threads | whole-number or `unsafe` Rust |
| **Verus** (Rust) | proofs written inside a Rust dialect | proves the code itself; measured: 142 proofs in 21 s | measured: 225 lines became 550, with 27 trusted statements | a small core in Rust that rarely changes, worth rewriting |
| **Aeneas** (Rust to Lean) | translates Rust to Lean, proofs there | the model is generated, not written | measured: 14.5 GB of tools, four small rewrites of the code, and a harmless swap of two steps broke the proof. Read: no async, no floats | pure Rust that stays still |
| **Dafny** | a language with built-in proofs; compiles to others | read: in one 2025 benchmark models solved 82% of its tasks, against 44% for Verus and 27% for Lean | the logic moves to another language, and generated code joins the build | a new, isolated algorithm |
| **Quint** | TLA+'s ideas in a syntax like TypeScript, with a simulator | easier to read | read: some properties about time still need TLC | the readers will not read TLA+ |
| **P** | state machines that send messages; can check logs of a running service | read: fits services and their logs | another language and tool chain | many services with one protocol |
| **Alloy** | small worlds of objects and relations | read: quick answers about structure | weak on long stories | permissions, data models |
| **Apalache** | TLA+ with a solver instead of listing states | read: large ranges of numbers | read: bounded length; not every specification | TLC does not finish because of numbers |
| **turmoil, madsim, loom, shuttle** (Rust), deterministic simulation in general | the real code with injected crashes, delays and thread orders | no model at all | read: clock, network and threads must be replaceable; finds, does not prove | the property tests with a script of moments are no longer enough; locks and atomics (loom) |
| **CrossHair** (Python) | a solver looks for a counterexample to a condition | read: needs no generator | its manual says that no counterexample does not mean the rule holds | an extra look at small pure functions |
| **Mutation testing** (cargo-mutants, mutmut, Stryker) | plants many small faults by itself | finds holes you did not think of | measured: 4 to 45 minutes per area, and changes that alter nothing must be sorted out by hand | once per area, to find new planted faults for `logic.json` |

Two more results, read: a team stopped checking recorded runs against its model after ten weeks, because model and code were too far
apart, so keep one action per port call; and in a study of property tests written by agents, 86% of the reports ranked highest were
real bugs, so property tests come first here.
