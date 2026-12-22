//! The rules of `payout` on the real code. One test per rule; a failure starts with the rule's ID.
use logic_example::payout::{Outcome, payout};
use proptest::prelude::*;

/// Small in a normal test run; the gate asks for many.
fn config() -> ProptestConfig {
    let cases = std::env::var("LOGIC_CASES").ok().and_then(|n| n.parse().ok());
    ProptestConfig { cases: cases.unwrap_or(300), failure_persistence: None, ..ProptestConfig::default() }
}

/// asked, balance, limit, lot. An amount is some whole lots, or one unit beside them, or the same as the one before it:
/// the limits are met exactly.
fn requests() -> impl Strategy<Value = [i64; 4]> {
    let lot = prop::sample::select(vec![1_i64, 2, 7, 10, 100, 997, 0, -1]);
    let amount = || (-1_i64..=12, prop::sample::select(vec![Some(0), Some(0), Some(-1), Some(1), None]));
    (lot, [amount(), amount(), amount()]).prop_map(|(lot, amounts)| {
        let mut request = [0, 0, 0, lot];
        let mut last = 0;
        for (place, (lots, beside)) in request.iter_mut().zip(amounts) {
            last = beside.map_or(last, |off| lots * lot.max(1) + off);
            *place = last;
        }
        request
    })
}

fn show([asked, balance, limit, lot]: [i64; 4]) -> String {
    format!("asked {asked}, balance {balance}, limit {limit}, lot {lot}")
}

proptest! {
    #![proptest_config(config())]

    #[test]
    fn pay_r1_never_above_asked_balance_or_limit(r in requests()) {
        let got = payout(r[0], r[1], r[2], r[3]).amount;
        let most = r[0].min(r[1]).min(r[2]);
        prop_assert!(got == 0 || got <= most, "PAY-R1: {}, expected at most {most}, got {got}", show(r));
    }

    #[test]
    fn pay_r2_whole_lots(r in requests()) {
        let got = payout(r[0], r[1], r[2], r[3]).amount;
        let whole = got == 0 || (got > 0 && r[3] > 0 && got % r[3] == 0);
        prop_assert!(whole, "PAY-R2: {}, expected 0 or whole lots, got {got}", show(r));
    }

    #[test]
    fn pay_r3_pays_the_largest_allowed_amount(r in requests()) {
        if r[0] > 0 && r[3] > 0 {
            let got = payout(r[0], r[1], r[2], r[3]).amount;
            let more = got + r[3];
            let fits = r[..3].iter().all(|limit| more <= *limit);
            prop_assert!(!fits, "PAY-R3: {}, expected at least {more}, got {got}", show(r));
        }
    }

    #[test]
    fn pay_r4_the_outcome_says_what_happened(r in requests()) {
        let got = payout(r[0], r[1], r[2], r[3]);
        let want = match got.amount {
            0 => Outcome::Refused,
            all if all == r[0] => Outcome::Paid,
            _ => Outcome::Cut,
        };
        prop_assert!(got.outcome == want, "PAY-R4: {}, expected {want:?}, got {got:?}", show(r));
    }

    #[test]
    fn pay_r5_an_invalid_request_is_refused(r in requests()) {
        if r[0] <= 0 || r[3] <= 0 {
            let got = payout(r[0], r[1], r[2], r[3]);
            let refused = got.outcome == Outcome::Refused && got.amount == 0;
            prop_assert!(refused, "PAY-R5: {}, expected refused 0, got {got:?}", show(r));
        }
    }
}
