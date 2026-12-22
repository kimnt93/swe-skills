----------------------------- MODULE PrimeInLet -----------------------------
(* A rare form: a LET name for a primed value. A shelf is filled to some     *)
(* level; a full one is marked in the same step.                             *)
EXTENDS Naturals
VARIABLES pieces, marked

Init == pieces = 0 /\ marked = FALSE
Fill ==
  LET now == pieces'
      full == {now} \subseteq {3}
  IN pieces' \in 1..3 /\ marked' = full
Spec == Init /\ [][Fill]_<<pieces, marked>>

(* Broken on purpose: a shelf with three pieces is marked. *)
NeverMarked == ~marked
=============================================================================
