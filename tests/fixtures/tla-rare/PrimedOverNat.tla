---------------------------- MODULE PrimedOverNat ----------------------------
(* A rare form: a function over Nat, used with a prime. The price of any     *)
(* number of pieces follows the price of one.                                *)
EXTENDS Naturals
VARIABLE price

Total == [n \in Nat |-> n * price]
Init == price = 1
Change == price' \in 1..3
Next == Change
Spec == Init /\ [][Next]_price

(* Broken on purpose: a step changes what two pieces cost. *)
SameTotal == [][Total'[2] = Total[2]]_price
=============================================================================
