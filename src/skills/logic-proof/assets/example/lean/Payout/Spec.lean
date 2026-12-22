import Payout.Rule
import Payout.Model
/-! What `payout` promises: docs/payouts.md, section 1. Statements only.

A statement names the request and the answer, never a helper of the model: a mistake there would change the promise
together with the model, and nothing would notice. -/
namespace Payout

/-- PAY-R1: a payout is never more than was asked for, than the balance, or than the limit. -/
def PAY_R1 : Rule Request where
  applies r := (payout r).amount ≠ 0
  holds r := (payout r).amount ≤ r.asked ∧ (payout r).amount ≤ r.balance ∧ (payout r).amount ≤ r.limit

/-- PAY-R2: money leaves in whole lots, and never a negative amount. -/
def PAY_R2 : Rule Request where
  applies r := (payout r).amount ≠ 0
  holds r := ∃ lots : Int, 0 < lots ∧ 0 < r.lot ∧ (payout r).amount = lots * r.lot

/-- PAY-R3: no larger number of whole lots was allowed. This is the rule that code which always refuses breaks. -/
def PAY_R3 : Rule Request where
  applies r := 0 < r.asked ∧ 0 < r.lot
  holds r := ∀ lots : Int, lots * r.lot ≤ r.asked → lots * r.lot ≤ r.balance → lots * r.lot ≤ r.limit →
    lots * r.lot ≤ (payout r).amount

/-- PAY-R4: the outcome says what happened to the amount. -/
def PAY_R4 : Rule Request where
  applies _ := True
  holds r :=
    ((payout r).outcome = .refused ↔ (payout r).amount = 0) ∧
    ((payout r).outcome = .paid ↔ (payout r).amount ≠ 0 ∧ (payout r).amount = r.asked)

/-- PAY-R5: a request for nothing, or with a lot that is not positive, is refused. -/
def PAY_R5 : Rule Request where
  applies r := r.asked ≤ 0 ∨ r.lot ≤ 0
  holds r := (payout r).outcome = .refused ∧ (payout r).amount = 0

end Payout
