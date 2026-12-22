// Package payout decides how much of a requested payout is paid out. Whole numbers of minor units.
package payout

// Outcome says what happened to a request.
type Outcome string

// The three outcomes.
const (
	Paid    Outcome = "paid"
	Cut     Outcome = "cut"
	Refused Outcome = "refused"
)

// Payout is the answer to a request.
type Payout struct {
	Outcome Outcome `json:"outcome"`
	Amount  int64   `json:"amount"`
}

// Decide returns the largest whole number of lots within asked, balance and limit.
func Decide(asked, balance, limit, lot int64) Payout {
	if asked <= 0 || lot <= 0 {
		return Payout{Outcome: Refused}
	}
	room := min(asked, balance, limit)
	if room < lot {
		return Payout{Outcome: Refused}
	}
	amount := room - room%lot
	if amount == asked {
		return Payout{Outcome: Paid, Amount: amount}
	}
	return Payout{Outcome: Cut, Amount: amount}
}
