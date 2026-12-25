---
name: principles
description: "House rules for engineering decisions: when to ask the human, the money path, a project's business rules, duplicates and retries, reporting a number. Open before asking, merging, or touching orders, fees or balances."
metadata:
  group: process
  summary: "House rules: when to ask, money path, business rules; the other principles on one page"
---

# Principles

Three rules bind every role. Read the one that applies, in full:

| Before you | Read |
|---|---|
| ask a question, wait for an answer, or call a decision open | [never-block-on-the-human](references/never-block-on-the-human.md) |
| merge, deploy, or rate a change's risk | [business-rules](references/business-rules.md) |
| touch orders, fills, executions, positions, balances, margin, risk limits, fees or P&L, or the messages and tables that carry them | [money-path](references/money-path.md) |

The others fit here. Other skills refer to them by name.

## The shape of a change

- **laziness-protocol**: one implementation means no interface, trait, `Protocol` or base class, unless it is a port
  the application layer owns (a repository, a publisher). No option, flag or dependency nobody asked for.
- **subtract-before-you-add**: what this change makes dead goes first, in its own green commit: functions, flags,
  Kafka consumers, readers of a column, environment variables with their `.env.example` lines. Dead code you only came
  across is reported, not removed.
- **sequence-verifiable-units**: one commit per unit, and the unit's check is green at each. Order: deletions, scaffold
  (types, ports, migrations), behaviour, cleanup. A migration is expand, migrate, contract, each its own pull request.
- **migrate-callers-then-delete-legacy-apis**: inside the repository, move every caller and delete the old API in the
  same pull request or the next one, with no compatibility layer between them. A contract someone else reads (a public
  `/v1` route, a Kafka topic, a column another service queries) goes expand, migrate, contract, with a dated removal.
- **build-the-lever**: many similar edits, or a data fix: commit the script that does it and the check that proves it
  (row counts, a checksum per batch), so that a reviewer can run it again.
- **redesign-from-first-principles**: a requirement does not fit: compare today's design with the one you would build
  now (the **architect** skill) before you add a flag, a special case in every handler or a mirror table.

## Data and boundaries

- **foundational-thinking**: the type and its table first, then the port, the adapter tested on real infrastructure,
  the use case, the handler. Decide who owns what concurrent actors share before you write logic.
- **model-the-domain**: a lifecycle is one state type and one transition function. An illegal move is refused and
  changes nothing; test every state with every event. Money is a decimal or integer minor units, with its currency.
  The domain does no I/O and reads no clock: time is an argument.
- **type-system-discipline**: distinct types for distinct ids and amounts; no `any`, `interface{}` or `dict[str, Any]`
  in the domain; types derived from the schema that owns them (OpenAPI, SQL, the message schema).
- **boundary-discipline**: parse and validate once, at the edge: a request struct, a domain event (or the dead-letter
  path with the reason), a row struct with no NULL inward, a typed client that holds timeouts and retries, and the one
  config module, which stops at start-up and names the missing variable, never its value. Inside, nothing is checked
  again.
- **make-operations-idempotent**: Kafka is at-least-once. Dedup by a stable key (`fill_id`, `event_id`) with a unique
  constraint and `INSERT ... ON CONFLICT DO NOTHING`, in the same transaction as the effect; commit the offset after
  that transaction, never before. **A Redis lock is never the only guard:** a crash before the commit loses the message,
  and an expired lock applies it twice. State that converges (totals, snapshots) is an upsert. A migration or backfill
  can run again: `IF NOT EXISTS`, batches keyed by id, a marker of the last one done. Prove it by sending the duplicate
  (`replay.py check --mutate duplicate`); for every order of crashes and retries, the **logic-proof** skill has a tested
  worker and consumer.
- **separate-before-serializing-shared-state**: one owner per key (a partition per account or symbol, a worktree per
  agent) before any lock. Where a single writer is the rule, as for a balance: `SELECT ... FOR UPDATE` or a `version`
  column, with a test of the race.
- **minimize-reader-load**: no pass-through layer, no mutable state at package or module level. A refactor that leaves
  the reader as many hops as before is not worth keeping.

## Proof

- **prove-it-works**: before "done", see `make verify` green on the committed head ([once, in
  CI](../build-slot/SKILL.md#steps)) and look at the changed thing itself: the route, the message, the row. Paste the command
  and the end of its output, or the link of the run, and say what you did not check.
- **fix-root-causes**: fix where the wrong value is made. A nil check on a value that cannot be missing, a retry of an
  error that always comes back and a swallowed exception are not fixes. The pull request names the cause and its
  evidence in one sentence.
- **attack-the-premise**: two fixes failed the same check: test the assumption they share before you write a third.
- **test-behavior-not-implementation**: assert the response, the row or the message, on real PostgreSQL, Redis and
  Kafka. No mock of your own adapter, no test that only checks that something was called.
- **explain-the-number**: report `metric: before -> after (median of N, spread), limited by X, work done Y, errors Z`.
  Same machine, data, build mode (release, `-race` off, `NODE_ENV=production`) and seed on both sides. Count the work and
  the errors: a fast run full of errors measures the error path, and a compiler may remove the loop (`b.Loop()`,
  `black_box`). Say what the gain is end to end. ML: a fixed validation split, several seeds, no leakage.
- **encode-lessons-in-structure**: a correction made twice becomes a type, a lint, a test or a CI step (the
  **correct** skill), and a sentence only when none of them can hold it.
- **guard-the-context-window**: large output goes to a file. Read logs and profiles through a filter; keep the finding,
  its `file:line` and the command.
