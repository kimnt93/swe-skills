/-! The model of `payout`, line by line as in `shop/payout.py:payout`. Whole numbers of minor units. -/
namespace Payout

structure Request where
  asked : Int
  balance : Int
  limit : Int
  lot : Int

inductive Outcome where
  | paid
  | cut
  | refused
  deriving DecidableEq

structure Answer where
  outcome : Outcome
  amount : Int

def payout (r : Request) : Answer :=
  if r.asked ≤ 0 ∨ r.lot ≤ 0 then ⟨.refused, 0⟩
  else
    let room := min (min r.asked r.balance) r.limit
    if room < r.lot then ⟨.refused, 0⟩
    else
      let amount := room - room % r.lot
      ⟨if amount = r.asked then .paid else .cut, amount⟩

end Payout
