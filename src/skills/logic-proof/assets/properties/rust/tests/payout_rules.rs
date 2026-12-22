//! The rules of `payout` on the real code. One test per rule; a failure starts with the rule's ID.
#![allow(clippy::unwrap_used, clippy::expect_used)]

mod cases;

use logic_example::payout::{payout, Outcome, Payout};
use proptest::prelude::*;
use serde_json::Value;

/// asked, balance, limit, lot. An amount is some whole lots, or one unit beside them, or the same
/// as the one before it: the limits are met exactly.
fn requests() -> impl Strategy<Value = [i64; 4]> {
    let lot = prop::sample::select(vec![1_i64, 2, 7, 10, 100, 997, 0, -1]);
    let amount = || {
        (
            -1_i64..=12,
            prop::sample::select(vec![Some(0), Some(0), Some(-1), Some(1), None]),
        )
    };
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

/// `keeps` gets a request and the answer, and says whether the rule holds and what it expects.
fn rule(id: &str, fixed: &[[i64; 4]], keeps: impl Fn([i64; 4], Payout) -> (bool, String)) {
    cases::rule(fixed, &requests(), |&request| {
        let [asked, balance, limit, lot] = request;
        let got = payout(asked, balance, limit, lot);
        let (holds, expected) = keeps(request, got);
        let case = format!("asked {asked}, balance {balance}, limit {limit}, lot {lot}");
        let wrong = || format!("{id}: {case}, expected {expected}, got {got:?}");
        holds.then_some(()).ok_or_else(wrong)
    });
}

#[test]
fn pay_r1_never_above_asked_balance_or_limit() {
    let fixed = [[500, 900, 300, 100]];
    rule("PAY-R1", &fixed, |[asked, balance, limit, _], got| {
        let most = asked.min(balance).min(limit);
        let holds = got.amount == 0 || got.amount <= most;
        (holds, format!("at most {most}"))
    });
}

#[test]
fn pay_r2_whole_lots() {
    let fixed = [[250, 900, 900, 100]];
    rule("PAY-R2", &fixed, |[.., lot], got| {
        let whole = if got.amount > 0 && lot > 0 {
            got.amount % lot == 0
        } else {
            got.amount == 0
        };
        (whole, "0 or whole lots".to_owned())
    });
}

#[test]
fn pay_r3_pays_the_largest_allowed_amount() {
    let fixed = [[250, 900, 900, 100]];
    rule("PAY-R3", &fixed, |[asked, balance, limit, lot], got| {
        let more = got.amount + lot;
        let fits = more <= asked.min(balance).min(limit);
        let valid = asked > 0 && lot > 0;
        (!valid || !fits, format!("at least {more}"))
    });
}

#[test]
fn pay_r4_the_outcome_says_what_happened() {
    let fixed = [300, 350, 50].map(|asked| [asked, 900, 900, 100]);
    rule("PAY-R4", &fixed, |[asked, ..], got| {
        let want = match got.amount {
            0 => Outcome::Refused,
            all if all == asked => Outcome::Paid,
            _ => Outcome::Cut,
        };
        (got.outcome == want, format!("{want:?}"))
    });
}

#[test]
fn pay_r5_an_invalid_request_is_refused() {
    let fixed = [[0, 900, 900, 100], [100, 900, 900, 0]];
    rule("PAY-R5", &fixed, |[asked, .., lot], got| {
        let refused = got.outcome == Outcome::Refused && got.amount == 0;
        let valid = asked > 0 && lot > 0;
        (valid || refused, "refused 0".to_owned())
    });
}

#[test]
fn saved_payout_answers() {
    for line in cases::read("saved/payout.jsonl").lines() {
        let pairs: Vec<(Value, Value)> = serde_json::from_str(line).expect("cases with answers");

        for (case, expected) in pairs {
            let part = |name: &str| case[name].as_i64().expect("a whole number");
            let answer = payout(part("asked"), part("balance"), part("limit"), part("lot"));
            let outcome = format!("{:?}", answer.outcome).to_lowercase();
            let got = serde_json::json!({"outcome": outcome, "amount": answer.amount});
            let advice = cases::ADVICE;
            assert!(
                got == expected,
                "{case}, expected {expected}, got {got}. {advice}"
            );
        }
    }
}
