//! The rules of the outbox on the real worker, with a death, an error or a slow call at any step.
//! One test per rule; a failure starts with the rule's ID.
#![allow(clippy::unwrap_used, clippy::expect_used)]

mod cases;

use std::collections::{BTreeMap, HashMap, HashSet, VecDeque};
use std::panic::{catch_unwind, resume_unwind, AssertUnwindSafe};

use logic_example::outbox::{work_once, Job, Sender, Store};
use proptest::prelude::*;
use serde_json::Value;

const LEASE: i64 = 30;

/// What happens at one call the worker makes through a port.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Moment {
    Ok,
    /// The process dies just before the call, or just after it.
    DiesBefore,
    DiesAfter,
    /// The call does nothing and returns an error.
    Fails,
    /// The call works, but returns an error.
    TimesOut,
    /// The lease runs out and another worker does a whole round before the call lands.
    Slow,
}
use Moment::{DiesAfter, DiesBefore, Fails, Ok as Fine, Slow, TimesOut};
const MOMENTS: [Moment; 6] = [Fine, DiesBefore, DiesAfter, Fails, TimesOut, Slow];

#[derive(Debug)]
struct PortFailed;
struct Died;

#[derive(Debug, Clone, PartialEq, serde::Serialize)]
#[serde(tag = "event", rename_all = "lowercase")]
enum Event {
    Claim {
        worker: String,
        job: i64,
        token: i64,
    },
    Send {
        worker: String,
        job: i64,
        new: bool,
    },
    Finish {
        worker: String,
        job: i64,
        token: i64,
        ok: bool,
    },
    Expire {
        job: i64,
    },
    Crash {
        worker: String,
    },
}

/// Runs the real worker behind ports that can fail. The product code is not changed for it.
struct World {
    now: i64,
    jobs: Vec<Job>,
    /// The sender delivers each key once.
    keys: HashSet<String>,
    delivered: HashMap<i64, usize>,
    script: VecDeque<Moment>,
    /// Workers inside a round; a slow call starts the next one.
    busy: usize,
    events: Vec<Event>,
}

impl World {
    fn new(jobs: i64, script: &[Moment]) -> Self {
        let job = |id: i64| Job {
            id,
            body: id.to_string(),
            done: false,
            token: 0,
            until: 0,
        };
        Self {
            now: 0,
            jobs: (1..=jobs).map(job).collect(),
            keys: HashSet::new(),
            delivered: HashMap::new(),
            script: script.iter().copied().collect(),
            busy: 0,
            events: Vec::new(),
        }
    }

    /// The clock moves past every lease.
    fn pass_time(&mut self) {
        let held = self
            .jobs
            .iter()
            .filter(|job| !job.done && job.until > self.now);
        self.events
            .extend(held.map(|job| Event::Expire { job: job.id }));
        self.now += LEASE;
    }

    fn worker(&self) -> String {
        format!("w{}", self.busy)
    }

    /// One worker handles one job.
    fn round(&mut self) {
        self.busy += 1;
        let depth = self.busy;
        let lived = match catch_unwind(AssertUnwindSafe(|| work_once(self, LEASE))) {
            Ok(answer) => answer.is_ok(),
            Err(why) if why.is::<Died>() => false,
            Err(why) => resume_unwind(why),
        };
        self.busy = depth;
        if !lived {
            let worker = self.worker(); // dead or gave up: for the job it is the same
            self.events.push(Event::Crash { worker });
        }
        self.busy -= 1;
    }

    /// Some rounds of the script, then healthy workers until nothing is left to do.
    fn play(mut self, rounds: usize) -> Self {
        for _ in 0..rounds {
            self.round();
            self.pass_time();
        }
        self.script.clear();
        for _ in 0..2 * self.jobs.len() {
            self.round();
        }
        self
    }

    fn call<T>(&mut self, action: impl FnOnce(&mut Self) -> T) -> Result<T, PortFailed> {
        let moment = self.script.pop_front().unwrap_or(Fine);
        match moment {
            DiesBefore => resume_unwind(Box::new(Died)), // a panic that prints nothing
            Fails => return Err(PortFailed),
            Slow => {
                self.pass_time();
                self.round();
            }
            _ => {}
        }
        let answer = action(self);
        match moment {
            DiesAfter => resume_unwind(Box::new(Died)),
            TimesOut => Err(PortFailed),
            _ => Ok(answer),
        }
    }
}

impl Store for World {
    type Error = PortFailed;

    fn claim(&mut self, lease: i64) -> Result<Option<Job>, PortFailed> {
        self.call(|world| {
            let now = world.now;
            let free = world.jobs.iter_mut().find_map(|job| {
                *job = job.claim(now, lease)?;
                Some(job.clone())
            })?;
            let worker = world.worker();
            world.events.push(Event::Claim {
                worker,
                job: free.id,
                token: free.token,
            });
            Some(free)
        })
    }

    fn finish(&mut self, id: i64, token: i64) -> Result<bool, PortFailed> {
        self.call(|world| {
            let job = world
                .jobs
                .iter_mut()
                .find(|job| job.id == id)
                .expect("a job of this world");
            let done = job.finish(token);
            let ok = done.is_some();
            *job = done.unwrap_or_else(|| job.clone());
            let worker = world.worker();
            world.events.push(Event::Finish {
                worker,
                job: id,
                token,
                ok,
            });
            ok
        })
    }
}

impl Sender for World {
    type Error = PortFailed;

    fn send(&mut self, key: &str, body: &str) -> Result<(), PortFailed> {
        self.call(|world| {
            let (job, new) = (
                body.parse().expect("a job's id"),
                world.keys.insert(key.to_owned()),
            );
            *world.delivered.entry(job).or_default() += usize::from(new);
            let worker = world.worker();
            world.events.push(Event::Send { worker, job, new });
        })
    }
}

/// How many jobs there are, and what happens at each call of the workers.
type Story = (i64, Vec<Moment>);

/// Plays the story of `logic.json`, then drawn ones; `broken` says what is wrong with a world.
fn rule(id: &str, fixed: &[Moment], broken: impl Fn(World) -> Option<String>) {
    let script = prop::collection::vec(prop::sample::select(MOMENTS.to_vec()), 0..=10);
    cases::rule(
        &[(1, fixed.to_vec())],
        &(1_i64..=3, script),
        |(jobs, script): &Story| {
            broken(World::new(*jobs, script).play(4)).map_or(Ok(()), |problem| {
                Err(format!("{id}: {jobs} jobs, script {script:?}, {problem}"))
            })
        },
    );
}

#[test]
fn out_r1_one_message_per_job() {
    rule("OUT-R1", &[Fine, DiesAfter], |world| {
        let most = world.delivered.into_values().max().unwrap_or(0);
        (most > 1).then(|| format!("expected 1 message for a job, got {most}"))
    });
}

#[test]
fn out_r2_every_saved_job_is_sent() {
    rule("OUT-R2", &[Fine, DiesBefore], |world| {
        let (jobs, sent) = (world.jobs.len(), world.delivered.len());
        (sent < jobs).then(|| format!("expected all sent, got {sent}"))
    });
}

#[test]
fn out_r3_done_only_after_the_message() {
    rule("OUT-R3", &[Fine, Fine, DiesAfter], |world| {
        let mut sent = HashSet::new();
        world.events.into_iter().find_map(|event| match event {
            Event::Send { job, .. } => {
                sent.insert(job);
                None
            }
            Event::Finish { job, ok: true, .. } if !sent.contains(&job) => Some(format!(
                "expected job {job} sent before done, got done first"
            )),
            _ => None,
        })
    });
}

#[test]
fn out_r4_only_the_latest_lease_may_finish() {
    rule("OUT-R4", &[Fine, Slow], |world| {
        let mut latest = HashMap::new();
        world.events.into_iter().find_map(|event| match event {
            Event::Claim { job, token, .. } => {
                latest.insert(job, token);
                None
            }
            Event::Finish {
                job,
                token,
                ok: true,
                ..
            } if latest[&job] != token => Some(format!(
                "expected lease {token} refused, got job {job} done"
            )),
            _ => None,
        })
    });
}

/// The runs that are recorded for the TLA+ model; they are the same each time.
fn runs() -> BTreeMap<String, Vec<Event>> {
    let runs: [(&str, i64, usize, &[Moment]); 6] = [
        ("calm", 2, 2, &[]),
        ("dies_with_the_job", 1, 1, &[Fine, DiesBefore]),
        ("dies_after_the_send", 2, 1, &[Fine, DiesAfter]),
        ("send_times_out", 1, 1, &[Fine, TimesOut]),
        ("slow_send", 1, 1, &[Fine, Slow]),
        ("slow_finish", 2, 2, &[Fine, Fine, Slow]),
    ];
    let play = |(name, jobs, rounds, script): (&str, i64, usize, &[Moment])| {
        (
            name.to_owned(),
            World::new(jobs, script).play(rounds).events,
        )
    };
    runs.into_iter().map(play).collect()
}

#[test]
fn saved_outbox_runs() {
    let (now, advice) = (runs(), cases::ADVICE);
    let files = std::fs::read_dir("saved/outbox")
        .expect("the saved runs")
        .count();
    assert!(
        files == now.len(),
        "expected {files} runs, got {}. {advice}",
        now.len()
    );

    for (name, events) in now {
        let text = cases::read(&format!("saved/outbox/{name}.json"));
        let expected: Vec<Value> = serde_json::from_str(&text).expect("a list of events");
        let got: Vec<Value> = events
            .iter()
            .map(|event| serde_json::json!(event))
            .collect();

        for n in 0..expected.len().max(got.len()) {
            let (old, new) = (expected.get(n), got.get(n));
            let at = n + 1;
            assert!(
                old == new,
                "run {name}, event {at}, expected {old:?}, got {new:?}. {advice}"
            );
        }
    }
}

/// The gate runs this one to record what the real worker does; without `LOGIC_RUNS` it writes
/// nothing.
#[test]
fn record_runs() {
    let Ok(folder) = std::env::var("LOGIC_RUNS") else {
        return;
    };

    for (name, events) in runs() {
        let line = |event: &Event| serde_json::to_string(event).expect("an event") + "\n";
        let lines: String = events.iter().map(line).collect();
        std::fs::write(format!("{folder}/{name}.ndjson"), lines).expect("the folder of the runs");
    }
}
