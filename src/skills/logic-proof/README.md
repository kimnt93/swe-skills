# logic-proof

You get the rules of risky logic written in plain words, and a report on which of them hold in the real code.
It only reports; it blocks no merge.

**Use it when:** a wrong result would lose money, repeat an action, damage saved data or let someone in. To run a recorded day through the code use `replay-test`; for ordinary tests use `tdd`.

**Ask for it like this:** "Prove that a payout is never larger than the balance" or "Check that a retry never sends the same payment twice", or run `/swe:logic-proof`.

**In this folder:**
- `scripts/logic_gate.py`: runs the checks and prints the report for the pull request.
- `references/`: how to write rules, each kind of check, the file that lists them, and how to review them. `assets/example`: a complete Python project. `assets/properties`: examples in Go, Rust and TypeScript, and for a data pipeline.
