----------------------------- MODULE InboxRules -----------------------------
(* What the consumer promises. Statements only.                              *)
EXTENDS Inbox

(* IN-R1: a message takes effect once, however often it is delivered. *)
IN_R1 == \A id \in Ids : Len(applied[id]) <= 1

(* IN-R2: an offset is committed only after the effect of its message was saved. *)
IN_R2 == \A n \in 1..committed : Len(applied[Topic[n]]) > 0

(* IN-R3: two consumers never both apply one message. *)
IN_R3 == \A id \in Ids : \A i, k \in 1..Len(applied[id]) : applied[id][i] = applied[id][k]

(* IN-R4: every message takes effect sooner or later. *)
IN_R4 == \A id \in Ids : <>(Len(applied[id]) > 0)

(* The topics of the configurations, which cannot hold a sequence themselves. *)
Short == <<"1", "2", "1">>
Long == <<"1", "2", "1", "3", "2">>
=============================================================================
