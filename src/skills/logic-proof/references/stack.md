# The building blocks of this stack

For each block: the step it is in a TLA+ model, what can go wrong around it, the rule that usually answers it, and where the
recorder sits. How to write the code is in the language skill (`go-code`, `py-code`, `rust-code`: their postgres, redis and kafka
references); this page only says what to state and check.

The model is checked by **everystate** in every run, without Java, and `run --full` ends with the word of **TLC**, which needs
Java ([TLA+](tla.md)). Property tests and Lean need neither.

| Block | Step in a model | What can go wrong | Usual rule | Recorder |
|---|---|---|---|---|
| **PostgreSQL transaction** | one action: all of it or nothing | the process dies before the commit (nothing happened), or after it but before it knows; a send inside it happens although it rolls back | nothing outside the database happens inside a transaction; a commit whose answer is lost is safe to repeat | behind the store port, when the transaction has committed |
| **Read, then write** in two transactions, or without a row lock | two actions | another replica writes between them: an update is lost, a limit is passed twice | decide and write in one transaction with the row locked, or in one `UPDATE ... WHERE` that states the condition | behind the store port, one event per transaction |
| **`FOR UPDATE SKIP LOCKED` claim** | one action that gives the job and, when the work outlives the transaction, a lease with a growing token | the worker dies with the job; its lease ends while it still works, and a second worker has the same job | a job whose lease ended can be claimed again; only the latest token may finish it | behind the store port: job, worker, token |
| **Redis lock with a time limit** | acquire is one action; "the lock ends" is its own action that may happen at any moment | the lock ends while its holder still works, so two hold it; Redis loses it in a failover | the lock is never the only protection: a row lock, a unique key or a token in PostgreSQL decides | behind the lock port, and at the write it protects |
| **Kafka consumer** (commit after the handler) | read, save the effect and commit the offset are three actions | the message comes again after a crash or a rebalance; the old owner still works while the new one starts; the producer sent it twice under two offsets | twice delivered takes effect once, by a unique key on the message's own ID saved with the effect; the offset is committed only after the effect | behind the store and the offsets ports; "partition assigned" is an event of the test world |
| **Queue with acknowledgements** (Redis streams, a broker that waits for an `ack`) | the same model as the Kafka consumer: the acknowledgement is the commit of the offset | the same: an entry that was not acknowledged comes again, also to another consumer | the same | behind the store and the acknowledgement ports |
| **Kafka producer** (idempotent, `acks=all`) | one action | an error or a time-out although the broker has the message; a new process sends it again: the producer's own idempotence covers only retries inside one process | every message carries a stable ID that consumers use as the key; order holds per key only | behind the publisher port |
| **Outbox table** | save the change and the job in one action; claim, send, finish are three more | dies after the send and before "done"; two workers have the job | the change and its job are saved together; sent at least once with the same key; done only after the send; only the latest lease finishes | behind the store and the sender ports, as in the examples |
| **HTTP call that times out** | the effect and the answer are two actions: the effect may have happened | a retry does it twice; giving up loses it | the same idempotency key on every try; an unknown result is asked for or tried again, never taken as "failed" | behind the client port: sent, new or repeated |
| **Scheduled job or Dagster run started twice** (retry, backfill, a manual run) | start; each write is an action | two runs of one partition at once; a run dies half way; the second run adds rows | a partition that runs twice is replaced, in one transaction; the result depends only on the partition, never on "now" | behind the writer; for tables usually property tests are enough |
| **Pathway writer after a restart** | the output of the last moments again | downstream gets the same rows twice; a late row changes a closed window | rows carry a key made from their content (`order_id`, window start); the reader keeps one per key; late rows are counted as dropped | at the reader: check it as a Kafka consumer |
| **Two service replicas** | the same action by two processes in any order | both read the old value; both run the "once a day" job; a counter in memory counts only its own part | shared state is decided in PostgreSQL; a schedule has one holder and its work still survives a second one | one worker name per replica |

## What to list as an assumption

What another system promises is not proved by your checks: "the provider delivers a key once", "the decimal library rounds half to
even", "the broker refuses a commit from a consumer that lost the partition". Write it under `assumptions` with a guard: a contract
test against the real thing (or its sandbox) in the live tests, or the production alert that shows it is no longer true. Neither can
exist: `{"none": "<why, and who checks it>"}`, which the report prints with exit 2. An assumption that says nothing about its guard fails
the gate.

## Which asset to start from

| Your code | Start from |
|---|---|
| an outbox, a job queue, a worker with a lease | `outbox` in `assets/example` (Python), `assets/properties/go`, `assets/properties/rust`; model `assets/example/tla` |
| a consumer that writes to a database | `inbox` in `assets/properties/go`, with its own `tla/` |
| a payment or an order sent over HTTP | `outbox`: the sender is the client; the key is the idempotency key |
| a partitioned asset or a feature table | `assets/properties/polars` |
| a limit, a fee, a split | `payout` in your language, and `assets/example/lean` |

The fakes behind the ports need no database and no broker. They show that **your steps** are right. That the SQL locks the row, and
that the broker does what you think, is for the live tests of the language skill.
