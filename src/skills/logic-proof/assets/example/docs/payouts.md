# Payouts and their messages

The source of the rules in `logic.json`. Amounts are whole numbers of the smallest unit of the currency.

## 1. How much is paid

1. A payout is never more than the customer asked for, holds, or may take out in one payout.
2. Money leaves in whole lots only.
3. Within 1 and 2 the customer gets as much as possible.
4. The answer says what happened: `paid` (all that was asked), `cut` (less), `refused` (nothing).
5. A request for nothing, or with a lot size that is not positive, is refused.

## 2. The message about a payout

1. The customer gets one message per saved job, never two.
2. A saved job is sent, even when a worker dies while it has the job.
3. A job is marked done only after its message was delivered.
4. Only the worker with the job's latest lease may mark it done.
