# replay-test

You get proof on a recorded day that changed code for orders, fills or messages still ends in the right state.
The day is played again with repeated events, which must change nothing.

**Use it when:** events that move money go through the changed code. For rules that must hold for every input use `logic-proof`; for a single case use `tdd`.

**Ask for it like this:** "Replay yesterday's fills through the new P&L code and compare the result" or "Play the recorded day again with every event twice and compare the positions", or run `/swe:replay-test`.

**In this folder:**
- `scripts/replay.py`: sends the events through your code and compares the end state with the saved one.
- `references/entrypoint.md`: the command that your service needs for this, in Go, Python and Rust.
