//! How much of a requested payout is paid out. Whole numbers of minor units.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome {
    Paid,
    Cut,
    Refused,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Payout {
    pub outcome: Outcome,
    pub amount: i64,
}

const REFUSED: Payout = Payout {
    outcome: Outcome::Refused,
    amount: 0,
};

#[must_use]
pub fn payout(asked: i64, balance: i64, limit: i64, lot: i64) -> Payout {
    if asked <= 0 || lot <= 0 {
        return REFUSED;
    }
    let room = asked.min(balance).min(limit);
    if room < lot {
        return REFUSED;
    }
    let amount = room - room % lot;
    let outcome = if amount == asked {
        Outcome::Paid
    } else {
        Outcome::Cut
    };
    Payout { outcome, amount }
}
