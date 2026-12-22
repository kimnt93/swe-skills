// The rules of Decide on the real code. One test per rule; a failure starts with the rule's ID.
// The last test compares Decide with its proved copy.
package payout_test

import (
	"encoding/json"
	"fmt"
	"testing"

	"pgregory.net/rapid"

	"example.com/logic/internal/cases"
	"example.com/logic/payout"
)

func TestMain(m *testing.M) { cases.Main(m) }

type request struct{ asked, balance, limit, lot int64 }

func (r request) valid() bool { return r.asked > 0 && r.lot > 0 }

// An amount is some whole lots, or one unit beside them, or the same as the one before it: limits
// are met exactly.
var requests = rapid.Custom(func(t *rapid.T) request {
	lot := rapid.SampledFrom([]int64{1, 2, 7, 10, 100, 997, 0, -1}).Draw(t, "lot")
	var values [3]int64
	var last int64
	for i := range values {
		amount := rapid.Int64Range(0, 69).Draw(t, "amount")
		if beside := amount % 5; beside != 4 {
			lots := amount/5 - 1
			last = lots*max(lot, 1) + []int64{0, 0, -1, 1}[beside]
		}
		values[i] = last
	}
	return request{values[0], values[1], values[2], lot}
})

// check says whether an answer keeps a rule, and what the rule expects.
type check func(r request, got payout.Payout) (ok bool, expected any)

// rule tries the fixed cases first, then drawn ones. The fixed ones are those of logic.json.
func rule(t *testing.T, id string, fixed []request, keeps check) {
	t.Helper()

	problem := func(r request) string {
		got := payout.Decide(r.asked, r.balance, r.limit, r.lot)
		if ok, expected := keeps(r, got); !ok {
			return fmt.Sprintf("%s: asked %d, balance %d, limit %d, lot %d, expected %v, got %s %d",
				id, r.asked, r.balance, r.limit, r.lot, expected, got.Outcome, got.Amount)
		}
		return ""
	}

	for _, r := range fixed {
		if found := problem(r); found != "" {
			t.Fatal(found)
		}
	}

	rapid.Check(t, func(t *rapid.T) {
		if found := problem(requests.Draw(t, "request")); found != "" {
			t.Fatal(found)
		}
	})
}

func TestPayR1NeverAboveAskedBalanceOrLimit(t *testing.T) {
	fixed := []request{{500, 900, 300, 100}}
	rule(t, "PAY-R1", fixed, func(r request, got payout.Payout) (bool, any) {
		most := min(r.asked, r.balance, r.limit)
		return got.Amount == 0 || got.Amount <= most, most
	})
}

func TestPayR2WholeLots(t *testing.T) {
	fixed := []request{{250, 900, 900, 100}}
	rule(t, "PAY-R2", fixed, func(r request, got payout.Payout) (bool, any) {
		if got.Amount <= 0 || r.lot <= 0 {
			return got.Amount == 0, "0"
		}
		return got.Amount%r.lot == 0, "0 or whole lots"
	})
}

func TestPayR3PaysTheLargestAllowedAmount(t *testing.T) {
	fixed := []request{{250, 900, 900, 100}}
	rule(t, "PAY-R3", fixed, func(r request, got payout.Payout) (bool, any) {
		more := got.Amount + r.lot
		fits := more <= min(r.asked, r.balance, r.limit)
		return !r.valid() || !fits, more
	})
}

func TestPayR4TheOutcomeSaysWhatHappened(t *testing.T) {
	fixed := []request{{300, 900, 900, 100}, {350, 900, 900, 100}, {50, 900, 900, 100}}
	rule(t, "PAY-R4", fixed, func(r request, got payout.Payout) (bool, any) {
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
	fixed := []request{{0, 900, 900, 100}, {100, 900, 900, 0}}
	rule(t, "PAY-R5", fixed, func(r request, got payout.Payout) (bool, any) {
		refused := payout.Payout{Outcome: payout.Refused}
		return r.valid() || got == refused, "refused 0"
	})
}

func TestSavedPayoutAnswers(t *testing.T) {
	for _, saved := range cases.Answers(t, "../saved/payout.jsonl") {
		var r struct{ Asked, Balance, Limit, Lot int64 }
		if err := json.Unmarshal(saved[0], &r); err != nil {
			t.Fatal(err)
		}

		var expected payout.Payout
		if err := json.Unmarshal(saved[1], &expected); err != nil {
			t.Fatal(err)
		}

		got := payout.Decide(r.Asked, r.Balance, r.Limit, r.Lot)
		if got != expected {
			t.Fatalf("%s, expected %v, got %v. %s", saved[0], expected, got, cases.Advice)
		}
	}
}
