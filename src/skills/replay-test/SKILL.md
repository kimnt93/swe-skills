---
name: replay-test
description: "Prove a money-path change on a recorded day, when orders, fills or messages flow through the changed code: replay the events, compare with a golden file, then again with duplicates and redeliveries. Script included."
metadata:
  group: process
  summary: "Prove money-path code on a recorded day, with duplicate and redelivery runs"
---

# Replay test

The **money-path** principle requires a replay when a stream of events (orders, fills, messages) goes through the
changed code, also when that code is only called on the way, such as a P&L function that the fill consumer calls. Only a
calculation that no stream reaches does without.

A unit test proves the case you thought of; a replay proves the day that happened. The runs with duplicates and
redeliveries prove that the code survives a broker that delivers more than once.

## Make the three pieces

1. **A recorded stream,** `testdata/replay/<name>.events.jsonl`: one event per line in the order the service read them,
   from a topic, a database export or a staging day. **Remove secrets and personal data.** Thousands of events, so CI can
   run it; a larger one may run at night.
2. **A replay command** in the service that runs the **real** domain and application code: events on stdin, the end state
   as one JSON object on stdout, without network, clock or randomness. The contract, with Go, Python and Rust shapes:
   [entrypoint](references/entrypoint.md).
3. **A golden file,** `testdata/replay/<name>.golden.json`: the expected end state, reviewed by a person once.

## Run it

In commands, `<this skill>` is the folder of this `SKILL.md`, and `<github skill>` (any `<name skill>`) is the folder
`github` beside it, or `<prefix>-github` in an install whose folders carry a prefix.

```bash
R=<this skill>/scripts/replay.py
python3 $R record --events testdata/replay/day.events.jsonl --cmd "go run ./cmd/replay" --golden testdata/replay/day.golden.json
python3 $R check  --events testdata/replay/day.events.jsonl --cmd "go run ./cmd/replay" --golden testdata/replay/day.golden.json
python3 $R check  ... --mutate duplicate      # every event twice: same end state
python3 $R check  ... --mutate redeliver:3    # after each event, the 3 before it again: same end state
```

Put the three `check` runs into the service's `make verify` (a `replay` target that `verify-static` calls), so CI and
every agent run them.

## Rules

- **Exact amounts:** the command prints money as strings or as integers of minor units, and the script compares exact
  decimals. A float in the state is a bug to fix, not a tolerance to add.
- **The golden file changes only on purpose.** `record` overwrites it only with `--force`. The pull request then says
  which behaviour changed and why, and a person reviews the difference.
- **Prove that the replay can fail:** break the code (apply a fill twice, drop the duplicate check), see
  `--mutate duplicate` fail, and undo it.
- **Say in the pull request what you did not replay:** market conditions, symbols or order types the stream does not
  have.
- Rules that must hold for every input, and the order of independent events: the [logic-proof](../logic-proof/SKILL.md)
  skill.
