---------------------------- MODULE InstanceInLet ----------------------------
(* A rare form: INSTANCE inside a LET. A worker may bill once the count it   *)
(* reads through the instance is two.                                        *)
EXTENDS Naturals
VARIABLES sent, billed

Count == LET Now == INSTANCE Counter WITH Value <- sent IN Now!Shown
Ready == {s \in SUBSET (0..2) : Count \in s}

Init == sent = 0 /\ billed = FALSE
Send == sent < 2 /\ sent' = sent + 1 /\ UNCHANGED billed
Bill == {2} \in Ready /\ billed' = TRUE /\ UNCHANGED sent
Next == Send \/ Bill
Spec == Init /\ [][Next]_<<sent, billed>>

(* Broken on purpose: two are sent, then billed. *)
NeverBilled == ~billed
=============================================================================
