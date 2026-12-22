//! Answers shared cases with the real code: one JSON object per line in, one per line out.
use std::io::{stdin, stdout, BufRead, BufWriter, Write};

use logic_example::payout::payout;

#[derive(serde::Deserialize)]
struct Case {
    asked: i64,
    balance: i64,
    limit: i64,
    lot: i64,
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut out = BufWriter::new(stdout().lock());
    for line in stdin().lock().lines() {
        let case: Case = serde_json::from_str(&line?)?;
        let answer = payout(case.asked, case.balance, case.limit, case.lot);
        let outcome = format!("{:?}", answer.outcome).to_lowercase();
        writeln!(
            out,
            r#"{{"outcome":"{outcome}","amount":{}}}"#,
            answer.amount
        )?;
    }
    Ok(())
}
