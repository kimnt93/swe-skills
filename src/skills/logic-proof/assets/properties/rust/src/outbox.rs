//! Sends each saved job once. A worker leases a job, sends it, then marks it done.
//!
//! Every decision is a method of `Job`, with no I/O, so it can be checked. The store adapter only
//! runs it in one transaction with the row locked.

/// One saved message and who may work on it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Job {
    pub id: i64,
    pub body: String,
    pub done: bool,
    /// Grows with every lease.
    pub token: i64,
    /// The latest lease runs out then.
    pub until: i64,
}

impl Job {
    /// Gives the job a new lease, unless it is done or somebody holds it.
    #[must_use]
    pub fn claim(&self, now: i64, lease: i64) -> Option<Self> {
        if self.done || self.until > now {
            return None;
        }
        Some(Self {
            token: self.token + 1,
            until: now + lease,
            ..self.clone()
        })
    }

    /// Marks the job done, unless a later lease was given.
    #[must_use]
    pub fn finish(&self, token: i64) -> Option<Self> {
        (token == self.token).then(|| Self {
            done: true,
            ..self.clone()
        })
    }
}

/// Holds the jobs. Each method is one transaction that locks the row, calls the method of `Job` and
/// saves its result.
pub trait Store {
    type Error;
    /// Leases the first job that `Job::claim` allows.
    fn claim(&mut self, lease: i64) -> Result<Option<Job>, Self::Error>;
    /// Runs `Job::finish` and says whether it was allowed.
    fn finish(&mut self, id: i64, token: i64) -> Result<bool, Self::Error>;
}

/// Delivers a message once per key. An error may come after the message was delivered.
pub trait Sender {
    type Error;
    fn send(&mut self, key: &str, body: &str) -> Result<(), Self::Error>;
}

/// Handles one job; `false` when no job is free. After an error the job stays leased, and is sent
/// again with the same key when the lease runs out.
pub fn work_once<E, P>(ports: &mut P, lease: i64) -> Result<bool, E>
where
    P: Store<Error = E> + Sender<Error = E>,
{
    let Some(job) = ports.claim(lease)? else {
        return Ok(false);
    };
    ports.send(&format!("job-{}", job.id), &job.body)?;
    ports.finish(job.id, job.token)?;
    Ok(true)
}
