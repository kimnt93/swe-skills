// The rules of Decide on the real code. One test per rule; a failure starts with the rule's ID.
package payout_test

import (
	"testing"

	"pgregory.net/rapid"

	"example.com/logic/internal/cases"
	"example.com/logic/payout"
)

func TestMain(m *testing.M) { cases.Main(m) }

type request struct{ asked, balance, limit, lot int64 }

// An amount is some whole lots, or one unit beside them, or the same as the one before it: limits are met exactly.
var requests = rapid.Custom(func(t *rapid.T) request {
	lot := rapid.SampledFrom([]int64{1, 2, 7, 10, 100, 997, 0, -1}).Draw(t, "lot")
	var values [3]int64
	var last int64
	for i := range values {
		amount := rapid.Int64Range(0, 69).Draw(t, "amount")
		if beside := amount % 5; beside != 4 {
			last = (amount/5-1)*max(lot, 1) + []int64{0, 0, -1, 1}[beside]
		}
		values[i] = last
	}
	return request{values[0], values[1], values[2], lot}
})

func rule(t *testing.T, id string, check func(r request, got payout.Payout) (ok bool, expected any)) {
	t.Helper()
	rapid.Check(t, func(t *rapid.T) {
		r := requests.Draw(t, "request")
		got := payout.Decide(r.asked, r.balance, r.limit, r.lot)
		if ok, expected := check(r, got); !ok {
			t.Fatalf("%s: asked %d, balance %d, limit %d, lot %d, expected %v, got %s %d",
				id, r.asked, r.balance, r.limit, r.lot, expected, got.Outcome, got.Amount)
		}
	})
}

func TestPayR1NeverAboveAskedBalanceOrLimit(t *testing.T) {
	rule(t, "PAY-R1", func(r request, got payout.Payout) (bool, any) {
		most := min(r.asked, r.balance, r.limit)
		return got.Amount == 0 || got.Amount <= most, most
	})
}

func TestPayR2WholeLots(t *testing.T) {
	rule(t, "PAY-R2", func(r request, got payout.Payout) (bool, any) {
		whole := got.Amount > 0 && r.lot > 0 && got.Amount%r.lot == 0
		return got.Amount == 0 || whole, "0 or whole lots"
	})
}

func TestPayR3PaysTheLargestAllowedAmount(t *testing.T) {
	rule(t, "PAY-R3", func(r request, got payout.Payout) (bool, any) {
		more := got.Amount + r.lot
		fits := more <= r.asked && more <= r.balance && more <= r.limit
		return r.asked <= 0 || r.lot <= 0 || !fits, more
	})
}

func TestPayR4TheOutcomeSaysWhatHappened(t *testing.T) {
	rule(t, "PAY-R4", func(r request, got payout.Payout) (bool, any) {
		want := payout.Cut
		switch got.Amount {
		case 0:
			want = payout.Refused
		case r.asked:
			want = payout.Paid
		}
		return got.Outcome == want, want
	})
}

func TestPayR5AnInvalidRequestIsRefused(t *testing.T) {
	rule(t, "PAY-R5", func(r request, got payout.Payout) (bool, any) {
		return (r.asked > 0 && r.lot > 0) || got == payout.Payout{Outcome: payout.Refused}, "refused 0"
	})
}
