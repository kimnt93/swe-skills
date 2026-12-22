import Payout.Spec
/-! Proofs of `Spec.lean`: per rule one theorem that it always holds, and one that some request reaches it. -/
namespace Payout

/-- The three ways through `payout`, so that each proof below is about numbers only. -/
theorem cases_of (r : Request) :
    ((r.asked ≤ 0 ∨ r.lot ≤ 0) ∧ payout r = ⟨.refused, 0⟩) ∨
    (0 < r.asked ∧ 0 < r.lot ∧ min (min r.asked r.balance) r.limit < r.lot ∧ payout r = ⟨.refused, 0⟩) ∨
    (∃ lots : Int, 0 < lots ∧ 0 < r.asked ∧ 0 < r.lot ∧
      lots * r.lot ≤ min (min r.asked r.balance) r.limit ∧
      min (min r.asked r.balance) r.limit < lots * r.lot + r.lot ∧
      payout r = ⟨if lots * r.lot = r.asked then .paid else .cut, lots * r.lot⟩) := by
  by_cases bad : r.asked ≤ 0 ∨ r.lot ≤ 0
  · exact .inl ⟨bad, by simp [payout, bad]⟩
  · right
    have asked : 0 < r.asked := by omega
    have lot : 0 < r.lot := by omega
    by_cases small : min (min r.asked r.balance) r.limit < r.lot
    · exact .inl ⟨asked, lot, small, by simp only [payout, bad, small, ite_true, ite_false]⟩
    · right
      generalize room_eq : min (min r.asked r.balance) r.limit = room at *
      have parts := Int.mul_ediv_add_emod room r.lot
      have low := Int.emod_nonneg room (Int.ne_of_gt lot)
      have high := Int.emod_lt_of_pos room lot
      have amount : room - room % r.lot = room / r.lot * r.lot := by
        rw [Int.mul_comm]; omega
      have some : 1 ≤ room / r.lot := (Int.le_ediv_iff_mul_le lot).mpr (by omega)
      refine ⟨room / r.lot, by omega, asked, lot, by omega, by omega, ?_⟩
      simp only [payout, bad, room_eq, small, ite_false, amount]

/-- With `lots` whole lots in the room and not one more, no larger number of lots fits. -/
theorem most_lots {lots other lot room : Int} (pos : 0 < lot) (top : room < lots * lot + lot)
    (fits : other * lot ≤ room) : other * lot ≤ lots * lot := by
  have : other * lot < (lots + 1) * lot := by rw [Int.add_mul]; omega
  have := Int.lt_of_mul_lt_mul_right this (Int.le_of_lt pos)
  exact Int.mul_le_mul_of_nonneg_right (by omega) (Int.le_of_lt pos)

theorem pay_r1 : PAY_R1.Always := by
  intro r reached
  simp only [PAY_R1] at reached ⊢
  rcases cases_of r with ⟨_, eq⟩ | ⟨_, _, _, eq⟩ | ⟨lots, _, _, _, low, _, eq⟩ <;> simp only [eq] at reached ⊢
  · exact absurd rfl reached
  · exact absurd rfl reached
  · omega

theorem pay_r2 : PAY_R2.Always := by
  intro r reached
  simp only [PAY_R2] at reached ⊢
  rcases cases_of r with ⟨_, eq⟩ | ⟨_, _, _, eq⟩ | ⟨lots, some, _, lot, _, _, eq⟩ <;> simp only [eq] at reached ⊢
  · exact absurd rfl reached
  · exact absurd rfl reached
  · exact ⟨lots, some, lot, rfl⟩

theorem pay_r3 : PAY_R3.Always := by
  intro r valid other asked balance limit
  simp only [PAY_R3] at valid
  rcases cases_of r with ⟨bad, _⟩ | ⟨_, lot, small, eq⟩ | ⟨lots, _, _, lot, _, top, eq⟩
  · omega
  · rw [eq]
    have fits : other * r.lot ≤ min (min r.asked r.balance) r.limit := by omega
    simpa using most_lots (lots := 0) lot (by omega) fits
  · rw [eq]
    have fits : other * r.lot ≤ min (min r.asked r.balance) r.limit := by omega
    exact most_lots lot top fits

theorem pay_r4 : PAY_R4.Always := by
  intro r _
  simp only [PAY_R4]
  rcases cases_of r with ⟨_, eq⟩ | ⟨_, _, _, eq⟩ | ⟨lots, some, _, lot, _, _, eq⟩ <;> simp only [eq]
  · simp
  · simp
  · have : 0 < lots * r.lot := Int.mul_pos some lot
    split <;> simp <;> omega

theorem pay_r5 : PAY_R5.Always := by
  intro r bad
  simp only [PAY_R5] at bad ⊢
  simp [payout, bad]

theorem pay_r1_reached : PAY_R1.Reached := ⟨⟨100, 100, 100, 1⟩, by simp only [PAY_R1]; decide⟩
theorem pay_r2_reached : PAY_R2.Reached := ⟨⟨100, 100, 100, 1⟩, by simp only [PAY_R2]; decide⟩
theorem pay_r3_reached : PAY_R3.Reached := ⟨⟨100, 100, 100, 1⟩, by simp only [PAY_R3]; decide⟩
theorem pay_r4_reached : PAY_R4.Reached := ⟨⟨100, 100, 100, 1⟩, trivial⟩
theorem pay_r5_reached : PAY_R5.Reached := ⟨⟨0, 100, 100, 1⟩, by simp only [PAY_R5]; decide⟩

end Payout
