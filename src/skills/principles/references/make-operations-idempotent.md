<!-- applies: Apply when designing a Kafka consumer, a retry, a job, a migration step, or any handler that can run twice after a crash. -->
# Make Operations Idempotent

The same input applied twice gives the same end state.

- Kafka is at-least-once: dedup by a stable key (`fill_id`, `event_id`) with a unique constraint and `INSERT ... ON CONFLICT DO NOTHING`, in the same transaction as the effect.
- A Redis lock is never the only guard: a crash before the commit loses the message, and an expired lock applies it twice.
- Commit the consumer offset after the database transaction commits, never before.
- Upserts over inserts for state that converges (current totals, snapshots).
- Migrations and backfills are re-runnable: `IF NOT EXISTS`, batches keyed by id, a marker of the last done batch.
- Prove it: send the duplicate in a test (`replay.py check --mutate duplicate`). For every order of crashes, retries and
  duplicates: the **logic-proof** skill, with a tested worker and consumer to start from.
