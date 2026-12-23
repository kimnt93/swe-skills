# Money Path

This rule covers orders, fills, executions, positions, balances, margin, risk limits, fees or P&L, and the messages and
tables that carry them. Such code is held to a higher bar than the rest of the stack, because a wrong answer there is a
loss, not a bug report.

- **Always rated `hard`, whatever the label says.** The review runs on row `hard` of the team's agent table. The work
  runs on `coding` when the table has [that row](../../bot-orchestration/references/routing.md), else on `hard`. Never
  `simple` or `medium`; an agent doing mechanical work (documents, change logs, running checks) neither writes nor
  reviews it.
- **Prove it on a replay, not only on unit tests.** When a stream of events (orders, fills, messages) goes
  through the changed code, also when that code is only called on the way, replay a recorded stream of market data,
  orders and fills through it, and diff positions, balances and P&L against a known-good result (the
  **replay-test** skill). Only a calculation that no stream reaches does without. A unit test proves the case you
  thought of; a replay proves the day that happened.
- **Idempotent under retries and duplicates.** Kafka is at-least-once and brokers resend fills.
  Every handler must give the same end state when a message arrives twice or out of order (the
  **make-operations-idempotent** principle). Test it by sending the duplicate (`replay.py check --mutate duplicate`).
- **State the rules and check them for every input.** Each promise about an amount, a limit or a state change has an ID, a
  source and a property test, and a proof or a model where the skill says so (the **logic-proof** skill).
- **Exact arithmetic.** Prices, quantities and amounts use decimal or integer minor units with an
  explicit rounding rule. Never floats for money.
- **Model the order lifecycle as a state machine** with named states and allowed transitions, not
  scattered booleans (the **model-the-domain** principle). An illegal transition is an error, logged
  and counted.
- **No auto-merge.** A money-path PR needs a human approval after the review.
- **A project only adds to this.** A high-risk path its [business rules](business-rules.md) add is held the same way.
  They remove nothing named here.
- **Say what you did not test.** Every money-path PR lists the scenarios it did not test.
