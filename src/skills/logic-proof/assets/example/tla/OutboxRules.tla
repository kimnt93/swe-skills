---------------------------- MODULE OutboxRules ----------------------------
(* What the outbox promises: docs/payouts.md, section 2. Statements only.    *)
EXTENDS Outbox

(* OUT-R1: the customer gets one message per job, never two. *)
OUT_R1 == \A j \in Jobs : delivered[j] <= 1

(* OUT-R2: every saved job is sent sooner or later. *)
OUT_R2 == \A j \in Jobs : <>(delivered[j] > 0)

(* OUT-R3: a job that is marked done was delivered. *)
OUT_R3 == \A j \in Jobs : done[j] => delivered[j] > 0

(* OUT-R4: only the worker with the latest lease marks a job done. *)
OUT_R4 == [][\A j \in Jobs : done'[j] /\ ~done[j] =>
               \E w \in Workers : at'[w] # at[w] /\ lease[w] = [job |-> j, token |-> token[j]]]_vars
=============================================================================
