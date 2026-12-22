//! The rules of the outbox on the real worker, with a death, an error or a slow call at any step. One test per rule; a
//! failure starts with the rule's ID.
use std::collections::{HashMap, HashSet, VecDeque};
use std::panic::{AssertUnwindSafe, catch_unwind, resume_unwind};

use logic_example::outbox::{Job, Sender, Store, work_once};
use proptest::prelude::*;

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
    Claim { worker: String, job: i64, token: i64 },
    Send { worker: String, job: i64, new: bool },
    Finish { worker: String, job: i64, token: i64, ok: bool },
    Expire { job: i64 },
    Crash { worker: String },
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
        let job = |id: i64| Job { id, body: id.to_string(), done: false, token: 0, until: 0 };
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
        let held = self.jobs.iter().filter(|job| !job.done && job.until > self.now);
        self.events.extend(held.map(|job| Event::Expire { job: job.id }));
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
            world.events.push(Event::Claim { worker, job: free.id, token: free.token });
            Some(free)
        })
    }

    fn finish(&mut self, id: i64, token: i64) -> Result<bool, PortFailed> {
        self.call(|world| {
            let job = world.jobs.iter_mut().find(|job| job.id == id).expect("a job of this world");
            let done = job.finish(token);
            let ok = done.is_some();
            *job = done.unwrap_or_else(|| job.clone());
            let worker = world.worker();
            world.events.push(Event::Finish { worker, job: id, token, ok });
            ok
        })
    }
}

impl Sender for World {
    type Error = PortFailed;

    fn send(&mut self, key: &str, body: &str) -> Result<(), PortFailed> {
        self.call(|world| {
            let (job, new) = (body.parse().expect("a job's id"), world.keys.insert(key.to_owned()));
            *world.delivered.entry(job).or_default() += usize::from(new);
            let worker = world.worker();
            world.events.push(Event::Send { worker, job, new });
        })
    }
}

/// Small in a normal test run; the gate asks for many.
fn config() -> ProptestConfig {
    let cases = std::env::var("LOGIC_CASES").ok().and_then(|n| n.parse().ok());
    ProptestConfig { cases: cases.unwrap_or(300), failure_persistence: None, ..ProptestConfig::default() }
}

fn scripts() -> impl Strategy<Value = Vec<Moment>> {
    prop::collection::vec(prop::sample::select(MOMENTS.to_vec()), 0..=10)
}

proptest! {
    #![proptest_config(config())]

    #[test]
    fn out_r1_one_message_per_job(jobs in 1_i64..=3, script in scripts()) {
        let most = World::new(jobs, &script).play(4).delivered.into_values().max().unwrap_or(0);
        prop_assert!(most <= 1, "OUT-R1: {jobs} jobs, script {script:?}, expected 1 message for a job, got {most}");
    }

    #[test]
    fn out_r2_every_saved_job_is_sent(jobs in 1_i64..=3, script in scripts()) {
        let sent = World::new(jobs, &script).play(4).delivered.len();
        prop_assert!(sent as i64 == jobs, "OUT-R2: {jobs} jobs, script {script:?}, expected all sent, got {sent}");
    }

    #[test]
    fn out_r3_done_only_after_the_message(jobs in 1_i64..=3, script in scripts()) {
        let mut sent = HashSet::new();
        for event in World::new(jobs, &script).play(4).events {
            match event {
                Event::Send { job, .. } => { sent.insert(job); }
                Event::Finish { job, ok: true, .. } => prop_assert!(sent.contains(&job),
                    "OUT-R3: {jobs} jobs, script {script:?}, expected job {job} sent before done, got done first"),
                _ => {}
            }
        }
    }

    #[test]
    fn out_r4_only_the_latest_lease_may_finish(jobs in 1_i64..=3, script in scripts()) {
        let mut latest = HashMap::new();
        for event in World::new(jobs, &script).play(4).events {
            match event {
                Event::Claim { job, token, .. } => { latest.insert(job, token); }
                Event::Finish { job, token, ok: true, .. } => prop_assert!(latest[&job] == token,
                    "OUT-R4: {jobs} jobs, script {script:?}, expected lease {token} refused, got job {job} done"),
                _ => {}
            }
        }
    }
}

/// The gate runs this one to record what the real worker does; without `LOGIC_RUNS` it writes nothing.
#[test]
fn record_runs() {
    let Ok(folder) = std::env::var("LOGIC_RUNS") else { return };
    let runs: [(&str, i64, usize, &[Moment]); 6] = [
        ("calm", 2, 2, &[]),
        ("dies_with_the_job", 1, 1, &[Fine, DiesBefore]),
        ("dies_after_the_send", 2, 1, &[Fine, DiesAfter]),
        ("send_times_out", 1, 1, &[Fine, TimesOut]),
        ("slow_send", 1, 1, &[Fine, Slow]),
        ("slow_finish", 2, 2, &[Fine, Fine, Slow]),
    ];
    for (name, jobs, rounds, script) in runs {
        let events = World::new(jobs, script).play(rounds).events;
        let lines: Vec<String> = events.iter().map(|e| serde_json::to_string(e).expect("an event")).collect();
        std::fs::write(format!("{folder}/{name}.ndjson"), lines.join("\n") + "\n").expect("the folder of the runs");
    }
}
