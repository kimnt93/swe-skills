---
name: interrogate
description: "Adversarial review of a diff or a design: adversaries try to break it, and only findings proven by a run survive. Use before shipping a contested or risky change, for 'challenge this', 'find blind spots', 'review this branch', and as the brief of the reviewer."
metadata:
  group: process
  summary: "Adversarial review where only findings proven by a run survive"
---

# Interrogate

Adversaries try to break the change. **A finding survives only when a command proves it.** Report
findings; don't fix them.

## Frame

- **Scope:** what the user names, else the branch diff from its merge base with `main`.
- **Intent:** restate it from the request, the commits, the PR body and the card.

## Fan out

- **You are an agent:** be the adversary yourself. Apply the attacks below one after another.
- **You are a bot (preferred for a PR):** you may start an Orca worker on the issue's
  [row](../bot-orchestration/references/routing.md) of the agent table to review in its own worktree
  ([start it](../bot-orchestration/SKILL.md#start-an-agent)). Only that row picks the model. A wide or
  risky change may get two, each read-only.
- **The person you work for asks for several adversaries at once:** each is a read-only subagent on that row
  ([harness map](../@PLUGIN@/references/harness.md)).

Work to this brief, or give it to each adversary with the scope and the intent:

> Break this change. Prove each finding with a run against the real code: a failing test, a repro
> script, or command output showing the wrong behaviour. Report the title, the exact command, the
> output it printed, and the output the intent requires. Leave out anything you did not run: style,
> naming, and risks that need a future change. No findings is a valid result.

Attacks worth trying in this stack:

| Area | Try |
|---|---|
| Go/Fiber API | missing or malformed body, wrong content type, huge payload, a missing header (`x-internal-service-token`), the response envelope on every error path |
| Kafka consumers | a duplicate message, out of order, a poison message, a crash between the DB commit and the offset commit |
| PostgreSQL | NULL or zero in each new column, a concurrent update of the same row, a migration on a big table |
| Python ML | a different seed, an empty or skewed batch, NaN and inf in features, train/serve skew |
| Rust | overflow, an empty input, a panic path (`unwrap`, indexing), a PyO3 call with the GIL held |
| Frontend | an API error envelope, a slow or empty response, a refresh mid-flow, keyboard-only use |
| security | each topic of [security-review](../security-review/SKILL.md#topics) the diff touches: another user's id, hostile input, a local fake receiver to see what leaves |
| amounts, limits, retries, permissions | each rule of `logic.json` at its edge and one unit beside it; what no rule says ([logic-proof](../logic-proof/references/rules.md)) |
| everything | a missing or blank env variable; `audit_api.py` and `probe_api.py` for services |

## Verify and report

Re-run every finding's command yourself. Keep it only if it reproduces **and** breaks the intent.
Merge findings with one root cause.

- **Intent:** the restatement.
- **Findings:** command, output, how it breaks the intent, who found it. Or "no verified findings".
- **Dropped:** per adversary, how many and why.
