//! What the tests of the rules share: how many cases they try, and what is saved.

use proptest::prelude::*;
use proptest::test_runner::TestRunner;

/// For a test that finds a difference with what `@PLUGIN@-logic-gate save` wrote: the answers of
/// the proved model and the runs that the TLA+ model accepted. Neither needs Lean or Java.
pub const ADVICE: &str = "A bug: fix the code. Changed on purpose: change the rule and the model, \
                          then run `@PLUGIN@-logic-gate save`.";

pub fn read(path: &str) -> String {
    std::fs::read_to_string(path).unwrap_or_else(|why| panic!("{path}: {why}"))
}

/// Tries the fixed cases first (those of `logic.json`), then drawn ones: 300 in a normal test run,
/// as many as `LOGIC_CASES` says under the gate. `keeps` says what is wrong with a case.
pub fn rule<S: Strategy>(
    fixed: &[S::Value],
    drawn: &S,
    keeps: impl Fn(&S::Value) -> Result<(), String>,
) {
    for case in fixed {
        let found = keeps(case);
        assert!(found.is_ok(), "{}", found.unwrap_err());
    }

    let cases = std::env::var("LOGIC_CASES").map_or(300, |n| n.parse().expect("a number"));
    let config = ProptestConfig {
        cases,
        failure_persistence: None,
        ..ProptestConfig::default()
    };
    let found =
        TestRunner::new(config).run(drawn, |case| keeps(&case).map_err(TestCaseError::fail));
    assert!(found.is_ok(), "{}", found.unwrap_err());
}
